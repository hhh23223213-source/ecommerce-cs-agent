"""ORM → API (camelCase) serializers matching the frontend TypeScript contracts."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..core.clock import money
from ..models import (
    AuditEvent,
    ConversationMessage,
    Customer,
    KnowledgeChunk,
    KnowledgeDocument,
    Order,
    PolicyRule,
    Product,
    Ticket,
    TicketMessage,
    TicketNote,
    User,
)


def serialize_product(product: Product) -> dict:
    return {
        "id": product.id,
        "name": product.name,
        "shortName": product.short_name,
        "category": product.category,
        "art": product.art,
        "price": money(product.price),
        "warrantyDays": product.warranty_days,
    }


def _customer_names(db: Session) -> dict[str, str]:
    return {row.id: row.name for row in db.scalars(select(Customer)).all()}


def serialize_order(order: Order, customer_name: str | None = None) -> dict:
    logistics = None
    if order.logistics is not None:
        logistics = {
            "company": order.logistics.company,
            "trackingNo": order.logistics.tracking_no,
            "status": order.logistics.status,
            "events": [
                {"at": event.at, "text": event.text, **({"location": event.location} if event.location else {})}
                for event in order.logistics.events
            ],
        }
    after_sales = None
    if order.after_sales is not None:
        record = order.after_sales
        after_sales = {
            "type": record.type,
            "status": record.status,
            "appliedAt": record.applied_at,
            "refundAmount": money(record.refund_amount) if record.refund_amount is not None else None,
            "note": record.note,
        }
    return {
        "id": order.id,
        "orderNo": order.order_no,
        "customerId": order.customer_id,
        "customerName": customer_name or "",
        "items": [
            {
                "productId": item.product_id,
                "name": item.name,
                "shortName": item.short_name,
                "art": item.art,
                "category": item.category,
                "spec": item.spec,
                "qty": item.qty,
                "unitPrice": money(item.unit_price),
            }
            for item in order.items
        ],
        "shippingFee": money(order.shipping_fee),
        "discount": money(order.discount),
        "total": money(order.total),
        "status": order.status,
        "placedAt": order.placed_at,
        "paidAt": order.paid_at,
        "signedAt": order.signed_at,
        "receiverMasked": order.receiver_masked,
        "addressMasked": order.address_masked,
        "logistics": logistics,
        "afterSales": after_sales,
    }


def serialize_orders(db: Session, orders: list[Order]) -> list[dict]:
    names = _customer_names(db)
    return [serialize_order(order, names.get(order.customer_id, "")) for order in orders]


def serialize_message(message: TicketMessage | ConversationMessage) -> dict:
    payload: dict = {
        "id": message.id,
        "role": message.role,
        "content": message.content,
        "at": message.at,
    }
    if message.status:
        payload["status"] = message.status
    if message.intent:
        payload["intent"] = message.intent
    if message.blocks:
        payload["blocks"] = message.blocks
    if message.citations:
        payload["citations"] = message.citations
    if message.traces:
        payload["traces"] = message.traces
    if message.choice_set:
        payload["choiceSet"] = message.choice_set
    if message.selected_choice:
        payload["selectedChoice"] = message.selected_choice
    if message.author_name:
        payload["authorName"] = message.author_name
    return payload


def _dedupe_citations(messages: list) -> list[dict]:
    seen: set[str] = set()
    result: list[dict] = []
    for message in messages:
        for citation in message.citations or []:
            key = f"{citation.get('docId')}/{citation.get('chunkId')}"
            if key in seen:
                continue
            seen.add(key)
            result.append(citation)
    return result


def _dedupe_traces(messages: list) -> list[dict]:
    seen: set[str] = set()
    result: list[dict] = []
    for message in messages:
        for trace in message.traces or []:
            trace_id = trace.get("id", "")
            if trace_id in seen:
                continue
            seen.add(trace_id)
            result.append(trace)
    return result


def serialize_ticket(ticket: Ticket, *, include_notes: bool = True) -> dict:
    return {
        "id": ticket.id,
        "ticketNo": ticket.ticket_no,
        "customerId": ticket.customer_id,
        "customerName": ticket.customer_name,
        "customerTint": ticket.customer_tint,
        "title": ticket.title,
        "intent": ticket.intent,
        "priority": ticket.priority,
        "status": ticket.status,
        "channel": ticket.channel,
        "createdAt": ticket.created_at,
        "updatedAt": ticket.updated_at,
        "assignedTo": ticket.assigned_to,
        "handoff": ticket.handoff,
        "handoffReason": ticket.handoff_reason,
        "unread": ticket.unread,
        "orderId": ticket.order_id,
        "summary": {
            "need": ticket.summary_need,
            "confirmed": ticket.summary_confirmed or [],
            "missing": ticket.summary_missing or [],
            "next": ticket.summary_next,
        },
        "messages": [serialize_message(message) for message in ticket.messages],
        "traces": _dedupe_traces(ticket.messages),
        "citations": _dedupe_citations(ticket.messages),
        "eligibility": ticket.eligibility,
        "notes": [
            {"id": note.id, "author": note.author, "at": note.at, "text": note.text}
            for note in ticket.notes
        ]
        if include_notes
        else [],
        "tags": ticket.tags or [],
        "slaDueAt": ticket.sla_due_at,
        "resolvedAt": ticket.resolved_at,
        "idempotencyKey": ticket.idempotency_key or "",
        "origin": ticket.origin,
    }


def serialize_doc(doc: KnowledgeDocument, *, include_embeddings: bool = False) -> dict:
    payload = {
        "id": doc.id,
        "title": doc.title,
        "category": doc.category,
        "version": doc.version,
        "status": doc.status,
        "effectiveAt": doc.effective_at,
        "updatedAt": doc.updated_at,
        "owner": doc.owner,
        "source": doc.source,
        "usageCount": doc.usage_count,
        "sections": [
            {
                "id": chunk.id,
                "heading": chunk.heading,
                "text": chunk.text,
                "terms": chunk.terms or [],
                **(
                    {"embedded": chunk.embedding is not None, "embeddedAt": chunk.embedded_at}
                    if include_embeddings
                    else {}
                ),
            }
            for chunk in doc.chunks
        ],
    }
    return payload


def serialize_rule(rule: PolicyRule) -> dict:
    return {
        "id": rule.id,
        "code": rule.code,
        "title": rule.title,
        "category": rule.category,
        "when": rule.when,
        "result": rule.result,
        "version": rule.version,
        "enabled": rule.enabled,
        "updatedAt": rule.updated_at,
        "updatedBy": rule.updated_by,
    }


def serialize_audit(event: AuditEvent) -> dict:
    return {
        "id": event.id,
        "at": event.at,
        "actor": event.actor,
        "tool": event.tool,
        "target": event.target,
        "summary": event.summary,
        "status": event.status,
        "durationMs": event.duration_ms,
        "risk": event.risk,
        "kind": event.kind,
    }


def serialize_customer(customer: Customer) -> dict:
    return {
        "id": customer.id,
        "name": customer.name,
        "tint": customer.tint,
        "avatarText": customer.avatar_text,
        "phoneMasked": customer.phone_masked,
        "level": customer.level,
    }


def serialize_user(user: User, customer: Customer | None = None) -> dict:
    profile: dict = {
        "id": user.id,
        "username": user.username,
        "role": user.role,
        "name": user.display_name,
        "avatarText": user.avatar_text or user.display_name[:1],
    }
    if user.role in ("agent", "admin"):
        profile["title"] = user.title or ("客服主管" if user.role == "agent" else "规则运营")
        profile["team"] = user.team or ("售后二组" if user.role == "agent" else "售后运营组")
    if customer is not None:
        profile["customer"] = serialize_customer(customer)
        profile["level"] = customer.level
    return profile
