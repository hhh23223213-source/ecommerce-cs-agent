"""Initialise / reset the local SQLite database and seed it from `backend/seed/seed.json`.

Usage (from the backend directory):
    python -m app.seed            # rebuild schema + seed data
    python -m app.seed --embed    # also compute embeddings for knowledge chunks
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from sqlalchemy.orm import Session

from .agent.llm import get_llm
from .core.clock import now_iso
from .core.config import settings
from .core.db import Base, SessionLocal, engine
from .models import (
    AfterSalesRecord,
    AuditEvent,
    Conversation,
    ConversationMessage,
    Customer,
    DailyMetric,
    IntentMetricSnapshot,
    KnowledgeChunk,
    KnowledgeDocument,
    Logistics,
    LogisticsEvent,
    Order,
    OrderItem,
    PolicyRule,
    Product,
    Ticket,
    TicketMessage,
    TicketNote,
    ToolMetricSnapshot,
    ToolTrace,
    User,
)
from .core.security import hash_password
from .rag.embeddings import EmbeddingService
from .services.knowledge import embed_text_for

SEED_PATH = Path(__file__).resolve().parents[1] / "seed" / "seed.json"

DEMO_USERS = [
    {
        "id": "u-1001",
        "username": "linzhixia",
        "role": "customer",
        "display_name": "林知夏",
        "customer_id": "c-1001",
        "avatar_text": "林",
    },
    {
        "id": "u-2001",
        "username": "zhouyuan",
        "role": "agent",
        "display_name": "周予安",
        "title": "客服主管",
        "team": "售后二组",
        "avatar_text": "周",
    },
    {
        "id": "u-3001",
        "username": "shenyan",
        "role": "admin",
        "display_name": "沈砚",
        "title": "规则运营",
        "team": "售后运营组",
        "avatar_text": "沈",
    },
]


def _load_seed() -> dict:
    return json.loads(SEED_PATH.read_text(encoding="utf-8"))


def _message_kwargs(message: dict) -> dict:
    return {
        "id": message["id"],
        "role": message["role"],
        "content": message["content"],
        "at": message["at"],
        "status": message.get("status"),
        "intent": message.get("intent"),
        "blocks": message.get("blocks") or None,
        "citations": message.get("citations") or None,
        "traces": message.get("traces") or None,
        "choice_set": message.get("choiceSet"),
        "selected_choice": message.get("selectedChoice"),
        "author_name": message.get("authorName"),
    }


def _seed_ticket(db: Session, data: dict) -> None:
    eligibility = data.get("eligibility")
    ticket = Ticket(
        id=data["id"],
        ticket_no=data["ticketNo"],
        customer_id=data["customerId"],
        customer_name=data["customerName"],
        customer_tint=data["customerTint"],
        title=data["title"],
        intent=data["intent"],
        priority=data["priority"],
        status=data["status"],
        channel=data.get("channel", "在线客服"),
        created_at=data["createdAt"],
        updated_at=data["updatedAt"],
        assigned_to=data.get("assignedTo"),
        handoff=bool(data.get("handoff")),
        handoff_reason=data.get("handoffReason"),
        unread=bool(data.get("unread")),
        order_id=data.get("orderId"),
        summary_need=data["summary"]["need"],
        summary_confirmed=list(data["summary"].get("confirmed") or []),
        summary_missing=list(data["summary"].get("missing") or []),
        summary_next=data["summary"].get("next", ""),
        eligibility=eligibility,
        tags=list(data.get("tags") or []),
        sla_due_at=data["slaDueAt"],
        resolved_at=data.get("resolvedAt"),
        idempotency_key=data.get("idempotencyKey"),
        origin="seed",
    )
    for seq, message in enumerate(data.get("messages") or []):
        ticket.messages.append(TicketMessage(seq=seq, **_message_kwargs(message)))
    for seq, note in enumerate(data.get("notes") or []):
        ticket.notes.append(
            TicketNote(id=note["id"], seq=seq, author=note["author"], at=note["at"], text=note["text"])
        )
    db.add(ticket)


def seed_database(db: Session, *, embed: bool = False, reset_schema: bool = True) -> dict:
    """Rebuild the schema and load the demo dataset. Returns row counts."""
    seed = _load_seed()

    if reset_schema:
        bind = db.get_bind()
        Base.metadata.drop_all(bind=bind)
        Base.metadata.create_all(bind=bind)
        db.expire_all()

    # ---- catalogue ----
    for item in seed["customers"]:
        db.add(
            Customer(
                id=item["id"],
                name=item["name"],
                tint=item["tint"],
                avatar_text=item["avatarText"],
                phone_masked=item["phoneMasked"],
                level=item["level"],
            )
        )
    for item in seed["products"]:
        db.add(
            Product(
                id=item["id"],
                name=item["name"],
                short_name=item["shortName"],
                category=item["category"],
                art=item["art"],
                price=item["price"],
                warranty_days=item["warrantyDays"],
            )
        )

    db.flush()

    # ---- orders ----
    for item in seed["orders"]:
        order = Order(
            id=item["id"],
            order_no=item["orderNo"],
            customer_id=item["customerId"],
            status=item["status"],
            shipping_fee=item["shippingFee"],
            discount=item["discount"],
            total=item["total"],
            placed_at=item["placedAt"],
            paid_at=item.get("paidAt"),
            signed_at=item.get("signedAt"),
            receiver_masked=item["receiverMasked"],
            address_masked=item["addressMasked"],
        )
        for seq, line in enumerate(item["items"]):
            order.items.append(
                OrderItem(
                    seq=seq,
                    product_id=line["productId"],
                    name=line["name"],
                    short_name=line["shortName"],
                    art=line["art"],
                    category=line["category"],
                    spec=line["spec"],
                    qty=line["qty"],
                    unit_price=line["unitPrice"],
                )
            )
        logistics = item.get("logistics")
        if logistics:
            logistics_row = Logistics(
                company=logistics["company"],
                tracking_no=logistics["trackingNo"],
                status=logistics["status"],
            )
            for seq, event in enumerate(logistics.get("events") or []):
                logistics_row.events.append(
                    LogisticsEvent(
                        seq=seq, at=event["at"], text=event["text"], location=event.get("location")
                    )
                )
            order.logistics = logistics_row
        after_sales = item.get("afterSales")
        if after_sales:
            order.after_sales = AfterSalesRecord(
                customer_id=item["customerId"],
                type=after_sales["type"],
                status=after_sales["status"],
                applied_at=after_sales["appliedAt"],
                refund_amount=after_sales.get("refundAmount"),
                note=after_sales["note"],
            )
        db.add(order)

    db.flush()

    # ---- knowledge ----
    for doc_index, item in enumerate(seed["knowledgeDocs"]):
        doc = KnowledgeDocument(
            id=item["id"],
            title=item["title"],
            category=item["category"],
            version=item["version"],
            status=item["status"],
            effective_at=item["effectiveAt"],
            updated_at=item["updatedAt"],
            owner=item["owner"],
            source=item["source"],
            usage_count=item["usageCount"],
            sort=doc_index,
        )
        for seq, section in enumerate(item["sections"]):
            doc.chunks.append(
                KnowledgeChunk(
                    id=section["id"],
                    seq=seq,
                    heading=section["heading"],
                    text=section["text"],
                    terms=list(section.get("terms") or []),
                    embedding=None,
                )
            )
        db.add(doc)

    db.flush()

    # ---- rules ----
    for rule_index, item in enumerate(seed["policyRules"]):
        db.add(
            PolicyRule(
                id=item["id"],
                code=item["code"],
                title=item["title"],
                category=item["category"],
                when=item["when"],
                result=item["result"],
                version=item["version"],
                enabled=bool(item["enabled"]),
                updated_at=item["updatedAt"],
                updated_by=item["updatedBy"],
                sort=rule_index,
            )
        )

    db.flush()

    # ---- audit seeds ----
    for item in seed["auditSeeds"]:
        db.add(
            AuditEvent(
                id=item["id"],
                at=item["at"],
                actor=item["actor"],
                tool=item["tool"],
                target=item["target"],
                summary=item["summary"],
                status=item["status"],
                duration_ms=item["durationMs"],
                risk=item["risk"],
                kind=item["kind"],
            )
        )

    db.flush()

    # ---- tickets ----
    for item in seed["ticketSeeds"]:
        _seed_ticket(db, item)

    db.flush()

    # ---- seeded conversation (customer c-1001, awaiting activation confirmation) ----
    initial_messages = seed["initialChatMessages"]
    first_at = initial_messages[0]["at"]
    last_at = initial_messages[-1]["at"]
    conversation = Conversation(
        id="cv-seed-1001",
        customer_id="c-1001",
        status="active",
        active=True,
        ticket_id=None,
        state={
            "pending": {"orderId": "o-1001", "afterSalesType": "退货", "need": "activation"},
            "readyToApply": None,
            "pendingAction": None,
            "contextOrderId": "o-1001",
        },
        created_at=first_at,
        updated_at=last_at,
    )
    for seq, message in enumerate(initial_messages):
        conversation.messages.append(ConversationMessage(seq=seq, **_message_kwargs(message)))
    db.add(conversation)

    db.flush()

    # ---- analytics ----
    for item in seed["analytics"]["daily"]:
        db.add(
            DailyMetric(
                date=item["date"],
                label=item["label"],
                consultations=item["consultations"],
                automated_resolved=item["automatedResolved"],
                handoffs=item["handoffs"],
                tickets_created=item["ticketsCreated"],
                avg_first_response_sec=item["avgFirstResponseSec"],
                tool_calls=item["toolCalls"],
                tool_failures=item["toolFailures"],
            )
        )
    for range_key, rows in seed["analytics"]["intent"].items():
        for index, item in enumerate(rows):
            db.add(
                IntentMetricSnapshot(
                    range_days=int(range_key),
                    intent=item["intent"],
                    consultations=item["consultations"],
                    handoffs=item["handoffs"],
                    avg_response_sec=item["avgResponseSec"],
                    sort=index,
                )
            )
    for range_key, rows in seed["analytics"]["tool"].items():
        for index, item in enumerate(rows):
            db.add(
                ToolMetricSnapshot(
                    range_days=int(range_key),
                    tool=item["tool"],
                    calls=item["calls"],
                    failures=item["failures"],
                    avg_duration_ms=item["avgDurationMs"],
                    sort=index,
                )
            )

    db.flush()

    # ---- users ----
    created_at = now_iso()
    password_hash = hash_password(settings.demo_password)
    for item in DEMO_USERS:
        db.add(
            User(
                id=item["id"],
                username=item["username"],
                password_hash=password_hash,
                role=item["role"],
                display_name=item["display_name"],
                customer_id=item.get("customer_id"),
                title=item.get("title"),
                team=item.get("team"),
                avatar_text=item.get("avatar_text"),
                is_active=True,
                created_at=created_at,
            )
        )

    db.flush()

    embedded = 0
    warning: str | None = None
    if embed:
        llm = get_llm()
        if llm.enabled:
            documents = db.query(KnowledgeDocument).all()
            service = EmbeddingService(llm)
            for doc in documents:
                chunks = list(doc.chunks)
                texts = [embed_text_for(doc.title, chunk.heading, chunk.text) for chunk in chunks]
                vectors = service.embed_texts(texts)
                if vectors is None:
                    warning = "embedding provider unavailable; keyword-only retrieval enabled"
                    break
                stamp = now_iso()
                for chunk, vector in zip(chunks, vectors):
                    chunk.embedding = vector
                    chunk.embedding_model = llm.embedding_model
                    chunk.embedded_at = stamp
                embedded += len(vectors)
        else:
            warning = "LLM disabled; embeddings skipped"

    db.commit()

    counts = {
        "customers": db.query(Customer).count(),
        "products": db.query(Product).count(),
        "orders": db.query(Order).count(),
        "tickets": db.query(Ticket).count(),
        "conversations": db.query(Conversation).count(),
        "documents": db.query(KnowledgeDocument).count(),
        "chunks": db.query(KnowledgeChunk).count(),
        "rules": db.query(PolicyRule).count(),
        "auditEvents": db.query(AuditEvent).count(),
        "users": db.query(User).count(),
        "embeddedChunks": embedded,
        "warning": warning,
    }
    return counts


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed the local demo database")
    parser.add_argument("--embed", action="store_true", help="compute embeddings for knowledge chunks")
    args = parser.parse_args()
    with SessionLocal() as db:
        counts = seed_database(db, embed=args.embed)
    print(json.dumps(counts, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
