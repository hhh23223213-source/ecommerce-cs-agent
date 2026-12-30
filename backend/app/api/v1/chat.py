"""Customer chat sessions and messages (Agent orchestrator entry point)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from ...core.db import get_db
from ...models import User
from ...schemas import SendMessageRequest
from ...services import chat as chat_service
from ..deps import customer_for, require_roles

router = APIRouter(prefix="/chat", tags=["chat"])


@router.get("/sessions/active")
def active_session(user: User = Depends(require_roles("customer")), db: Session = Depends(get_db)) -> dict:
    customer = customer_for(db, user)
    return chat_service.active_payload(db, customer)


@router.post("/sessions", status_code=status.HTTP_201_CREATED)
def create_session(user: User = Depends(require_roles("customer")), db: Session = Depends(get_db)) -> dict:
    customer = customer_for(db, user)
    return chat_service.reset_active_session(db, customer)


@router.get("/sessions/{conversation_id}/messages")
def session_messages(
    conversation_id: str,
    user: User = Depends(require_roles("customer")),
    db: Session = Depends(get_db),
) -> dict:
    customer = customer_for(db, user)
    conversation = chat_service.get_conversation_for_customer(db, customer, conversation_id)
    return chat_service.conversation_payload(db, conversation)


@router.post("/sessions/{conversation_id}/messages")
def send_message(
    conversation_id: str,
    payload: SendMessageRequest,
    user: User = Depends(require_roles("customer")),
    db: Session = Depends(get_db),
) -> dict:
    customer = customer_for(db, user)
    return chat_service.send_message(
        db,
        customer=customer,
        conversation_id=conversation_id,
        text=payload.text,
        selected_choice_label=payload.selectedChoiceLabel,
        forced_intent=payload.forceIntent,
        forced_order_id=payload.orderId,
    )
