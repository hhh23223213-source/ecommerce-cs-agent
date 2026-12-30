"""Policy rule access."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..agent.data import RuleData
from ..agent.policy import RULE_VERSION
from ..models import PolicyRule
from .serializers import serialize_rule


def list_rules(db: Session) -> list[PolicyRule]:
    return list(db.scalars(select(PolicyRule).order_by(PolicyRule.id)).all())


def load_rule_data(db: Session) -> list[RuleData]:
    return [
        RuleData(
            id=rule.id,
            code=rule.code,
            title=rule.title,
            category=rule.category,
            when=rule.when,
            result=rule.result,
            version=rule.version,
            enabled=rule.enabled,
            updated_at=rule.updated_at,
            updated_by=rule.updated_by,
        )
        for rule in list_rules(db)
    ]


def serialize_rules(db: Session) -> list[dict]:
    return [serialize_rule(rule) for rule in list_rules(db)]
