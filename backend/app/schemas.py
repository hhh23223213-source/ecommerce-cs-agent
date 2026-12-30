"""Request schemas (Pydantic v2)."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

AfterSalesType = Literal["退货", "换货", "退款"]
Priority = Literal["普通", "高", "紧急"]
IntentName = Literal[
    "LOGISTICS_QUERY",
    "RETURN_POLICY",
    "REFUND_PROGRESS",
    "PRODUCT_QUALITY_COMPLAINT",
    "ORDER_QUERY",
    "TICKET_QUERY",
    "HUMAN_HANDOFF",
    "OTHER",
]


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=128)


class DemoSessionRequest(BaseModel):
    role: Literal["customer", "agent", "admin"]


class SendMessageRequest(BaseModel):
    text: str = Field(min_length=1, max_length=1000)
    selectedChoiceLabel: str | None = None
    forceIntent: IntentName | None = None
    orderId: str | None = None


class EligibilityCheckRequest(BaseModel):
    orderId: str
    afterSalesType: AfterSalesType = "退货"
    activation: Literal["unactivated", "activated", "unknown"] | None = None
    sealedBroken: bool | None = None
    reason: Literal["change-mind", "quality", "unknown"] | None = None


class TicketSummaryIn(BaseModel):
    need: str = ""
    confirmed: list[str] = Field(default_factory=list)
    missing: list[str] = Field(default_factory=list)
    next: str = ""


class TicketCreateRequest(BaseModel):
    title: str = Field(min_length=1, max_length=160)
    intent: IntentName = "OTHER"
    priority: Priority = "普通"
    orderId: str | None = None
    summary: TicketSummaryIn = Field(default_factory=TicketSummaryIn)
    handoff: bool = False
    handoffReason: str | None = None
    tags: list[str] = Field(default_factory=list)
    customerId: str | None = None
    idempotencyKey: str | None = None


class TicketReplyRequest(BaseModel):
    content: str = Field(min_length=1, max_length=2000)


class TicketNoteRequest(BaseModel):
    text: str = Field(min_length=1, max_length=2000)


class DocCreateRequest(BaseModel):
    title: str = Field(min_length=1, max_length=160)
    category: str = Field(min_length=1, max_length=16)
    version: str = Field(default="v1.0", max_length=16)
    effectiveAt: str | None = None
    content: str = Field(min_length=1)
    keywords: str = ""
    source: str = ""


class DocStatusRequest(BaseModel):
    status: Literal["已生效", "索引中", "草稿", "已停用"]


class RuleUpdateRequest(BaseModel):
    enabled: bool
