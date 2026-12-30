"""SQLAlchemy 2.0 models — mirrors docs/电商售后客服Agent_项目设计与实施文档.md §6."""

from __future__ import annotations

from decimal import Decimal

from sqlalchemy import JSON, Boolean, ForeignKey, Integer, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .core.db import Base


class User(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    username: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(256))
    role: Mapped[str] = mapped_column(String(16), index=True)  # customer | agent | admin
    display_name: Mapped[str] = mapped_column(String(64))
    customer_id: Mapped[str | None] = mapped_column(String(32), ForeignKey("customers.id"), nullable=True)
    title: Mapped[str | None] = mapped_column(String(64), nullable=True)
    team: Mapped[str | None] = mapped_column(String(64), nullable=True)
    avatar_text: Mapped[str | None] = mapped_column(String(8), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[str] = mapped_column(String(32))


class Customer(Base):
    __tablename__ = "customers"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    name: Mapped[str] = mapped_column(String(64))
    tint: Mapped[str] = mapped_column(String(16))
    avatar_text: Mapped[str] = mapped_column(String(8))
    phone_masked: Mapped[str] = mapped_column(String(32))
    level: Mapped[str] = mapped_column(String(64))


class Product(Base):
    __tablename__ = "products"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    name: Mapped[str] = mapped_column(String(128))
    short_name: Mapped[str] = mapped_column(String(64))
    category: Mapped[str] = mapped_column(String(16))
    art: Mapped[str] = mapped_column(String(16))
    price: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    warranty_days: Mapped[int] = mapped_column(Integer, default=0)


class Order(Base):
    __tablename__ = "orders"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    order_no: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    customer_id: Mapped[str] = mapped_column(String(32), ForeignKey("customers.id"), index=True)
    status: Mapped[str] = mapped_column(String(16))
    shipping_fee: Mapped[Decimal] = mapped_column(Numeric(10, 2), default=Decimal("0"))
    discount: Mapped[Decimal] = mapped_column(Numeric(10, 2), default=Decimal("0"))
    total: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    placed_at: Mapped[str] = mapped_column(String(32))
    paid_at: Mapped[str | None] = mapped_column(String(32), nullable=True)
    signed_at: Mapped[str | None] = mapped_column(String(32), nullable=True)
    receiver_masked: Mapped[str] = mapped_column(String(64))
    address_masked: Mapped[str] = mapped_column(String(128))

    items: Mapped[list[OrderItem]] = relationship(
        back_populates="order", cascade="all, delete-orphan", order_by="OrderItem.seq"
    )
    logistics: Mapped[Logistics | None] = relationship(
        back_populates="order", cascade="all, delete-orphan", uselist=False
    )
    after_sales: Mapped[AfterSalesRecord | None] = relationship(
        back_populates="order", cascade="all, delete-orphan", uselist=False
    )


class OrderItem(Base):
    __tablename__ = "order_items"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    order_id: Mapped[str] = mapped_column(String(32), ForeignKey("orders.id"), index=True)
    seq: Mapped[int] = mapped_column(Integer, default=0)
    product_id: Mapped[str] = mapped_column(String(32))
    name: Mapped[str] = mapped_column(String(128))
    short_name: Mapped[str] = mapped_column(String(64))
    art: Mapped[str] = mapped_column(String(16))
    category: Mapped[str] = mapped_column(String(16))
    spec: Mapped[str] = mapped_column(String(64))
    qty: Mapped[int] = mapped_column(Integer, default=1)
    unit_price: Mapped[Decimal] = mapped_column(Numeric(10, 2))

    order: Mapped[Order] = relationship(back_populates="items")


class Logistics(Base):
    __tablename__ = "logistics"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    order_id: Mapped[str] = mapped_column(String(32), ForeignKey("orders.id"), unique=True)
    company: Mapped[str] = mapped_column(String(32))
    tracking_no: Mapped[str] = mapped_column(String(48))
    status: Mapped[str] = mapped_column(String(16))

    order: Mapped[Order] = relationship(back_populates="logistics")
    events: Mapped[list[LogisticsEvent]] = relationship(
        back_populates="logistics", cascade="all, delete-orphan", order_by="LogisticsEvent.seq"
    )


class LogisticsEvent(Base):
    __tablename__ = "logistics_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    logistics_id: Mapped[int] = mapped_column(Integer, ForeignKey("logistics.id"), index=True)
    seq: Mapped[int] = mapped_column(Integer, default=0)
    at: Mapped[str] = mapped_column(String(32))
    text: Mapped[str] = mapped_column(String(128))
    location: Mapped[str | None] = mapped_column(String(64), nullable=True)

    logistics: Mapped[Logistics] = relationship(back_populates="events")


class AfterSalesRecord(Base):
    __tablename__ = "after_sales"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    order_id: Mapped[str] = mapped_column(String(32), ForeignKey("orders.id"), unique=True)
    customer_id: Mapped[str] = mapped_column(String(32), index=True)
    type: Mapped[str] = mapped_column(String(16))
    status: Mapped[str] = mapped_column(String(16))
    applied_at: Mapped[str] = mapped_column(String(32))
    refund_amount: Mapped[Decimal | None] = mapped_column(Numeric(10, 2), nullable=True)
    note: Mapped[str] = mapped_column(Text)

    order: Mapped[Order] = relationship(back_populates="after_sales")


class Conversation(Base):
    __tablename__ = "conversations"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    customer_id: Mapped[str] = mapped_column(String(32), ForeignKey("customers.id"), index=True)
    status: Mapped[str] = mapped_column(String(16), default="active")
    active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    ticket_id: Mapped[str | None] = mapped_column(String(32), ForeignKey("tickets.id"), nullable=True)
    state: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[str] = mapped_column(String(32))
    updated_at: Mapped[str] = mapped_column(String(32))

    messages: Mapped[list[ConversationMessage]] = relationship(
        back_populates="conversation", cascade="all, delete-orphan", order_by="ConversationMessage.seq"
    )


class ConversationMessage(Base):
    __tablename__ = "messages"

    id: Mapped[str] = mapped_column(String(48), primary_key=True)
    conversation_id: Mapped[str] = mapped_column(String(32), ForeignKey("conversations.id"), index=True)
    seq: Mapped[int] = mapped_column(Integer, default=0)
    role: Mapped[str] = mapped_column(String(16))
    content: Mapped[str] = mapped_column(Text)
    at: Mapped[str] = mapped_column(String(32))
    status: Mapped[str | None] = mapped_column(String(16), nullable=True)
    intent: Mapped[str | None] = mapped_column(String(32), nullable=True)
    blocks: Mapped[list | None] = mapped_column(JSON, nullable=True)
    citations: Mapped[list | None] = mapped_column(JSON, nullable=True)
    traces: Mapped[list | None] = mapped_column(JSON, nullable=True)
    choice_set: Mapped[str | None] = mapped_column(String(32), nullable=True)
    selected_choice: Mapped[str | None] = mapped_column(String(64), nullable=True)
    author_name: Mapped[str | None] = mapped_column(String(64), nullable=True)

    conversation: Mapped[Conversation] = relationship(back_populates="messages")


class Ticket(Base):
    __tablename__ = "tickets"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    ticket_no: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    customer_id: Mapped[str] = mapped_column(String(32), ForeignKey("customers.id"), index=True)
    customer_name: Mapped[str] = mapped_column(String(64))
    customer_tint: Mapped[str] = mapped_column(String(16))
    title: Mapped[str] = mapped_column(String(160))
    intent: Mapped[str] = mapped_column(String(32))
    priority: Mapped[str] = mapped_column(String(8))
    status: Mapped[str] = mapped_column(String(8), index=True)
    channel: Mapped[str] = mapped_column(String(16), default="在线客服")
    created_at: Mapped[str] = mapped_column(String(32))
    updated_at: Mapped[str] = mapped_column(String(32), index=True)
    assigned_to: Mapped[str | None] = mapped_column(String(64), nullable=True)
    handoff: Mapped[bool] = mapped_column(Boolean, default=False)
    handoff_reason: Mapped[str | None] = mapped_column(String(160), nullable=True)
    unread: Mapped[bool] = mapped_column(Boolean, default=True)
    order_id: Mapped[str | None] = mapped_column(String(32), ForeignKey("orders.id"), nullable=True)
    summary_need: Mapped[str] = mapped_column(Text, default="")
    summary_confirmed: Mapped[list] = mapped_column(JSON, default=list)
    summary_missing: Mapped[list] = mapped_column(JSON, default=list)
    summary_next: Mapped[str] = mapped_column(Text, default="")
    eligibility: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    tags: Mapped[list] = mapped_column(JSON, default=list)
    sla_due_at: Mapped[str] = mapped_column(String(32))
    resolved_at: Mapped[str | None] = mapped_column(String(32), nullable=True)
    idempotency_key: Mapped[str | None] = mapped_column(String(160), nullable=True, index=True)
    origin: Mapped[str] = mapped_column(String(16), default="chat")

    messages: Mapped[list[TicketMessage]] = relationship(
        back_populates="ticket", cascade="all, delete-orphan", order_by="TicketMessage.seq"
    )
    notes: Mapped[list[TicketNote]] = relationship(
        back_populates="ticket", cascade="all, delete-orphan", order_by="TicketNote.seq"
    )


class TicketMessage(Base):
    __tablename__ = "ticket_messages"

    id: Mapped[str] = mapped_column(String(48), primary_key=True)
    ticket_id: Mapped[str] = mapped_column(String(32), ForeignKey("tickets.id"), index=True)
    seq: Mapped[int] = mapped_column(Integer, default=0)
    role: Mapped[str] = mapped_column(String(16))
    content: Mapped[str] = mapped_column(Text)
    at: Mapped[str] = mapped_column(String(32))
    status: Mapped[str | None] = mapped_column(String(16), nullable=True)
    intent: Mapped[str | None] = mapped_column(String(32), nullable=True)
    blocks: Mapped[list | None] = mapped_column(JSON, nullable=True)
    citations: Mapped[list | None] = mapped_column(JSON, nullable=True)
    traces: Mapped[list | None] = mapped_column(JSON, nullable=True)
    choice_set: Mapped[str | None] = mapped_column(String(32), nullable=True)
    selected_choice: Mapped[str | None] = mapped_column(String(64), nullable=True)
    author_name: Mapped[str | None] = mapped_column(String(64), nullable=True)

    ticket: Mapped[Ticket] = relationship(back_populates="messages")


class TicketNote(Base):
    __tablename__ = "ticket_notes"

    id: Mapped[str] = mapped_column(String(48), primary_key=True)
    ticket_id: Mapped[str] = mapped_column(String(32), ForeignKey("tickets.id"), index=True)
    seq: Mapped[int] = mapped_column(Integer, default=0)
    author: Mapped[str] = mapped_column(String(64))
    at: Mapped[str] = mapped_column(String(32))
    text: Mapped[str] = mapped_column(Text)

    ticket: Mapped[Ticket] = relationship(back_populates="notes")


class ToolTrace(Base):
    __tablename__ = "tool_traces"

    id: Mapped[str] = mapped_column(String(48), primary_key=True)
    conversation_id: Mapped[str | None] = mapped_column(String(32), nullable=True, index=True)
    ticket_id: Mapped[str | None] = mapped_column(String(32), nullable=True, index=True)
    message_id: Mapped[str | None] = mapped_column(String(48), nullable=True)
    tool: Mapped[str] = mapped_column(String(40), index=True)
    label: Mapped[str] = mapped_column(String(64))
    input_summary: Mapped[str] = mapped_column(Text)
    output_summary: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(16))
    duration_ms: Mapped[int] = mapped_column(Integer, default=0)
    risk: Mapped[str] = mapped_column(String(8), default="低")
    at: Mapped[str] = mapped_column(String(32), index=True)


class KnowledgeDocument(Base):
    __tablename__ = "knowledge_documents"

    id: Mapped[str] = mapped_column(String(48), primary_key=True)
    title: Mapped[str] = mapped_column(String(160))
    category: Mapped[str] = mapped_column(String(16))
    version: Mapped[str] = mapped_column(String(16))
    status: Mapped[str] = mapped_column(String(16), index=True)
    effective_at: Mapped[str] = mapped_column(String(16))
    updated_at: Mapped[str] = mapped_column(String(32))
    owner: Mapped[str] = mapped_column(String(64))
    source: Mapped[str] = mapped_column(String(64))
    usage_count: Mapped[int] = mapped_column(Integer, default=0)
    sort: Mapped[int] = mapped_column(Integer, default=0)

    chunks: Mapped[list[KnowledgeChunk]] = relationship(
        back_populates="document", cascade="all, delete-orphan", order_by="KnowledgeChunk.seq"
    )


class KnowledgeChunk(Base):
    __tablename__ = "knowledge_chunks"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    document_id: Mapped[str] = mapped_column(String(48), ForeignKey("knowledge_documents.id"), index=True)
    seq: Mapped[int] = mapped_column(Integer, default=0)
    heading: Mapped[str] = mapped_column(String(160))
    text: Mapped[str] = mapped_column(Text)
    terms: Mapped[list] = mapped_column(JSON, default=list)
    embedding: Mapped[list | None] = mapped_column(JSON, nullable=True)
    embedding_model: Mapped[str | None] = mapped_column(String(48), nullable=True)
    embedded_at: Mapped[str | None] = mapped_column(String(32), nullable=True)

    document: Mapped[KnowledgeDocument] = relationship(back_populates="chunks")


class PolicyRule(Base):
    __tablename__ = "policy_rules"

    id: Mapped[str] = mapped_column(String(48), primary_key=True)
    code: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    title: Mapped[str] = mapped_column(String(160))
    category: Mapped[str] = mapped_column(String(16))
    when: Mapped[str] = mapped_column(Text)
    result: Mapped[str] = mapped_column(Text)
    version: Mapped[str] = mapped_column(String(16))
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    updated_at: Mapped[str] = mapped_column(String(32))
    updated_by: Mapped[str] = mapped_column(String(64))
    sort: Mapped[int] = mapped_column(Integer, default=0)


class AuditEvent(Base):
    __tablename__ = "audit_events"

    id: Mapped[str] = mapped_column(String(48), primary_key=True)
    at: Mapped[str] = mapped_column(String(32), index=True)
    actor: Mapped[str] = mapped_column(String(64))
    tool: Mapped[str] = mapped_column(String(64))
    target: Mapped[str] = mapped_column(String(160))
    summary: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(8))
    duration_ms: Mapped[int] = mapped_column(Integer, default=0)
    risk: Mapped[str] = mapped_column(String(8))
    kind: Mapped[str] = mapped_column(String(16), index=True)


class DailyMetric(Base):
    __tablename__ = "daily_metrics"

    date: Mapped[str] = mapped_column(String(10), primary_key=True)
    label: Mapped[str] = mapped_column(String(8))
    consultations: Mapped[int] = mapped_column(Integer)
    automated_resolved: Mapped[int] = mapped_column(Integer)
    handoffs: Mapped[int] = mapped_column(Integer)
    tickets_created: Mapped[int] = mapped_column(Integer)
    avg_first_response_sec: Mapped[float] = mapped_column(Numeric(6, 2))
    tool_calls: Mapped[int] = mapped_column(Integer)
    tool_failures: Mapped[int] = mapped_column(Integer)


class IntentMetricSnapshot(Base):
    __tablename__ = "intent_metric_snapshots"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    range_days: Mapped[int] = mapped_column(Integer, index=True)
    intent: Mapped[str] = mapped_column(String(32))
    consultations: Mapped[int] = mapped_column(Integer)
    handoffs: Mapped[int] = mapped_column(Integer)
    avg_response_sec: Mapped[float] = mapped_column(Numeric(6, 2))
    sort: Mapped[int] = mapped_column(Integer, default=0)


class ToolMetricSnapshot(Base):
    __tablename__ = "tool_metric_snapshots"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    range_days: Mapped[int] = mapped_column(Integer, index=True)
    tool: Mapped[str] = mapped_column(String(40))
    calls: Mapped[int] = mapped_column(Integer)
    failures: Mapped[int] = mapped_column(Integer)
    avg_duration_ms: Mapped[int] = mapped_column(Integer)
    sort: Mapped[int] = mapped_column(Integer, default=0)
