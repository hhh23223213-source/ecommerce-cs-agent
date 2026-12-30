"""Ticket API: customer's own tickets + staff workbench operations."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Header, Query, Response, status
from sqlalchemy.orm import Session

from ...core.db import get_db
from ...core.errors import api_error
from ...models import Ticket, User
from ...schemas import TicketCreateRequest, TicketNoteRequest, TicketReplyRequest
from ...services import audit as audit_service
from ...services import orders as orders_service
from ...services import tickets as tickets_service
from ...services.serializers import serialize_ticket
from ..deps import customer_for, get_current_user, require_roles

router = APIRouter(prefix="/tickets", tags=["tickets"])

STAFF = require_roles("agent", "admin")


def _view(db: Session, ticket: Ticket, *, as_customer: bool) -> dict:
    return serialize_ticket(ticket, include_notes=not as_customer)


@router.get("")
def list_tickets(
    status_filter: str | None = Query(None, alias="status"),
    q: str | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    as_customer = user.role == "customer"
    customer_id = customer_for(db, user).id if as_customer else None
    tickets = tickets_service.serialize_tickets(db, customer_id=customer_id)
    if status_filter:
        tickets = [ticket for ticket in tickets if ticket["status"] == status_filter]
    if q and q.strip():
        needle = q.strip().lower()
        tickets = [
            ticket
            for ticket in tickets
            if any(
                needle in str(field).lower()
                for field in (
                    ticket["ticketNo"],
                    ticket["title"],
                    ticket["customerName"],
                    ticket["intent"],
                    ticket["assignedTo"] or "",
                )
            )
        ]
    return {"tickets": tickets}


@router.get("/{ref}")
def get_ticket(ref: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    as_customer = user.role == "customer"
    customer_id = customer_for(db, user).id if as_customer else None
    ticket = tickets_service.get_ticket_or_404(db, ref, customer_id=customer_id)
    return {"ticket": _view(db, ticket, as_customer=as_customer)}


@router.post("", status_code=status.HTTP_201_CREATED)
def create_ticket(
    payload: TicketCreateRequest,
    response: Response,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    as_customer = user.role == "customer"
    if as_customer:
        customer = customer_for(db, user)
        customer_id = customer.id
    else:
        if not payload.customerId:
            raise api_error(422, "customer_required", "客服代建工单需要提供 customerId")
        customer_id = payload.customerId

    if payload.orderId:
        orders_service.get_order_or_404(
            db, payload.orderId, customer_id=customer_id if as_customer else None
        )
    key = idempotency_key or payload.idempotencyKey
    ticket, created = tickets_service.create_ticket(
        db,
        customer_id=customer_id,
        title=payload.title,
        intent=payload.intent,
        priority=payload.priority,
        order_id=payload.orderId,
        summary=payload.summary.model_dump(),
        handoff=payload.handoff,
        handoff_reason=payload.handoffReason,
        idempotency_key=key,
        tags=payload.tags,
        origin="workbench" if not as_customer else "portal",
        unread=not as_customer,
        actor=f"{'客服' if not as_customer else '顾客'} {user.display_name}",
        write_audit=True,
    )
    db.commit()
    if not created:
        response.status_code = status.HTTP_200_OK
    return {"ticket": _view(db, ticket, as_customer=as_customer), "created": created}


@router.post("/{ref}/read")
def mark_read(ref: str, user: User = Depends(STAFF), db: Session = Depends(get_db)) -> dict:
    ticket = tickets_service.get_ticket_or_404(db, ref)
    tickets_service.mark_read(db, ticket)
    db.commit()
    return {"ticket": serialize_ticket(ticket)}


@router.post("/{ref}/takeover")
def takeover(ref: str, user: User = Depends(STAFF), db: Session = Depends(get_db)) -> dict:
    ticket = tickets_service.get_ticket_or_404(db, ref)
    tickets_service.take_over(db, ticket, user.display_name)
    db.commit()
    return {"ticket": serialize_ticket(ticket)}


@router.post("/{ref}/messages")
def reply(
    ref: str, payload: TicketReplyRequest, user: User = Depends(STAFF), db: Session = Depends(get_db)
) -> dict:
    ticket = tickets_service.get_ticket_or_404(db, ref)
    tickets_service.reply_as_agent(db, ticket, user.display_name, payload.content)
    db.commit()
    return {"ticket": serialize_ticket(ticket)}


@router.post("/{ref}/notes")
def add_note(ref: str, payload: TicketNoteRequest, user: User = Depends(STAFF), db: Session = Depends(get_db)) -> dict:
    ticket = tickets_service.get_ticket_or_404(db, ref)
    tickets_service.add_note(db, ticket, user.display_name, payload.text)
    db.commit()
    return {"ticket": serialize_ticket(ticket)}


@router.post("/{ref}/resolve")
def resolve(ref: str, user: User = Depends(STAFF), db: Session = Depends(get_db)) -> dict:
    ticket = tickets_service.get_ticket_or_404(db, ref)
    tickets_service.resolve_ticket(db, ticket, user.display_name)
    db.commit()
    return {"ticket": serialize_ticket(ticket)}


@router.post("/{ref}/reopen")
def reopen(ref: str, user: User = Depends(STAFF), db: Session = Depends(get_db)) -> dict:
    ticket = tickets_service.get_ticket_or_404(db, ref)
    tickets_service.reopen_ticket(db, ticket, user.display_name)
    audit_service.record_audit(
        db,
        actor=f"客服 {user.display_name}",
        tool="reopen_ticket",
        target=ticket.ticket_no,
        summary="工单重新打开，由客服继续跟进",
        kind="handoff",
        risk="低",
    )
    db.commit()
    return {"ticket": serialize_ticket(ticket)}
