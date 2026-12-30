"""Policy rules: list + toggle (takes effect immediately for eligibility checks)."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from ...agent.policy import RULE_VERSION
from ...core.clock import now_iso
from ...core.db import get_db
from ...core.errors import not_found
from ...models import PolicyRule, User
from ...schemas import RuleUpdateRequest
from ...services import audit as audit_service
from ...services import rules as rules_service
from ...services.serializers import serialize_rule
from ..deps import require_roles

router = APIRouter(prefix="/admin/rules", tags=["rules"])

STAFF = require_roles("agent", "admin")
ADMIN = require_roles("admin")


@router.get("")
def list_rules(user: User = Depends(STAFF), db: Session = Depends(get_db)) -> dict:
    return {"version": RULE_VERSION, "rules": rules_service.serialize_rules(db)}


@router.patch("/{rule_id}")
def update_rule(
    rule_id: str, payload: RuleUpdateRequest, user: User = Depends(ADMIN), db: Session = Depends(get_db)
) -> dict:
    rule = db.get(PolicyRule, rule_id) or db.scalar(select(PolicyRule).where(PolicyRule.code == rule_id))
    if rule is None:
        raise not_found("规则不存在")
    if rule.enabled == payload.enabled:
        return {"rule": serialize_rule(rule), "version": RULE_VERSION, "changed": False}
    rule.enabled = payload.enabled
    rule.updated_at = now_iso()
    rule.updated_by = user.display_name
    verb = "启用" if payload.enabled else "停用"
    audit_service.record_audit(
        db,
        actor=f"运营 {user.display_name}",
        tool="toggle_policy_rule",
        target=f"{rule.code} · {rule.version}",
        summary=f"{verb}规则 {rule.code}《{rule.title}》，后续资格预判立即按新配置执行",
        kind="tool",
        risk="中",
        at=rule.updated_at,
    )
    db.commit()
    return {"rule": serialize_rule(rule), "version": RULE_VERSION, "changed": True}
