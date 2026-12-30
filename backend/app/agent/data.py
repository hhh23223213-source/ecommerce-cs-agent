"""Lightweight domain dataclasses shared by the agent flow, policy engine and retrieval."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class LogisticsEventData:
    at: str
    text: str
    location: str | None = None


@dataclass
class LogisticsData:
    company: str
    tracking_no: str
    status: str
    events: list[LogisticsEventData] = field(default_factory=list)


@dataclass
class AfterSalesData:
    type: str
    status: str
    applied_at: str
    refund_amount: float | None
    note: str


@dataclass
class ItemData:
    product_id: str
    name: str
    short_name: str
    art: str
    category: str
    spec: str
    qty: int
    unit_price: float
    warranty_days: int = 0


@dataclass
class OrderData:
    id: str
    order_no: str
    customer_id: str
    customer_name: str
    items: list[ItemData]
    shipping_fee: float
    discount: float
    total: float
    status: str
    placed_at: str
    paid_at: str | None
    signed_at: str | None
    receiver_masked: str
    address_masked: str
    logistics: LogisticsData | None = None
    after_sales: AfterSalesData | None = None


@dataclass
class TicketData:
    id: str
    ticket_no: str
    customer_id: str
    title: str
    intent: str
    priority: str
    status: str
    order_id: str | None
    idempotency_key: str | None
    handoff: bool = False


@dataclass
class RuleData:
    id: str
    code: str
    title: str
    category: str
    when: str
    result: str
    version: str
    enabled: bool
    updated_at: str
    updated_by: str


def to_plain(value: Any) -> Any:
    """Recursively convert dataclasses into plain dicts (for JSON columns)."""
    if hasattr(value, "__dataclass_fields__"):
        return {key: to_plain(getattr(value, key)) for key in value.__dataclass_fields__}
    if isinstance(value, dict):
        return {key: to_plain(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [to_plain(item) for item in value]
    return value
