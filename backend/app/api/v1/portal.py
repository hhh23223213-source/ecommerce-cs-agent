"""Bootstrap payloads for the three areas (portal / staff / admin share staff bootstrap)."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ...agent.policy import RULE_VERSION
from ...core.config import settings
from ...core.db import get_db
from ...models import Customer, User
from ...rag.retrieval import MIN_RELEVANCE, VEC_MIN_SIMILARITY
from ...services import audit as audit_service
from ...services import knowledge as knowledge_service
from ...services import orders as orders_service
from ...services import rules as rules_service
from ...services import tickets as tickets_service
from ...services.serializers import serialize_user
from ..deps import customer_for, get_current_user, require_roles

router = APIRouter(prefix="/bootstrap", tags=["bootstrap"])


@router.get("/portal")
def bootstrap_portal(user: User = Depends(require_roles("customer")), db: Session = Depends(get_db)) -> dict:
    customer = customer_for(db, user)
    return {
        "profile": serialize_user(user, customer),
        "products": orders_service.serialize_products(db),
        "orders": orders_service.list_orders_for(db, customer_id=customer.id),
        "tickets": tickets_service.serialize_tickets(db, customer_id=customer.id),
        "ruleVersion": RULE_VERSION,
    }


@router.get("/staff")
def bootstrap_staff(user: User = Depends(require_roles("agent", "admin")), db: Session = Depends(get_db)) -> dict:
    customer = db.get(Customer, user.customer_id) if user.customer_id else None
    return {
        "profile": serialize_user(user, customer),
        "products": orders_service.serialize_products(db),
        "orders": orders_service.list_orders_for(db),
        "tickets": tickets_service.serialize_tickets(db),
        "docs": knowledge_service.list_docs(db, include_embeddings=True),
        "ruleVersion": RULE_VERSION,
        "rules": rules_service.serialize_rules(db),
        "audit": audit_service.list_audit(db),
        "retrieval": {
            "minRelevance": MIN_RELEVANCE,
            "vectorMinSimilarity": VEC_MIN_SIMILARITY,
            "llmEnabled": settings.llm_ready,
            "embeddingModel": settings.llm_embedding_model,
            "llmModel": settings.llm_model,
        },
    }
