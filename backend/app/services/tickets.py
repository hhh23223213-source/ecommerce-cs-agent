"""Ticket lifecycle: idempotent creation, takeover, reply, notes, resolve, reopen."""

from __future__ import annotations

import re
import uuid
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from ..core.clock import add_minutes, now_iso, parse_iso
from ..core.errors import api_error, conflict, forbidden, not_found
from ..models import Customer, Ticket, TicketMessage, TicketNote
from . import audit as audit_service
from .serializers import serialize_ticket

SLA_MINUTES = {"紧急": 20, "高": 90, "普通": 120}
PRIORITIES = ("普通", "高", "紧急")


def _ticket_load():
    return selectinload(Ticket.messages), selectinload(Ticket.notes)


def list_tickets(db: Session, *, customer_id: str | None = None) -> list[Ticket]:
    stmt = select(Ticket).options(*_ticket_load())
    if customer_id:
        stmt = stmt.where(Ticket.customer_id == customer_id)
    stmt = stmt.order_by(Ticket.updated_at.desc(), Ticket.created_at.desc())
    return list(db.scalars(stmt).all())


def serialize_tickets(db: Session, *, customer_id: str | None = None) -> list[dict]:
    include_notes = customer_id is None
    return [serialize_ticket(ticket, include_notes=include_notes) for ticket in list_tickets(db, customer_id=customer_id)]


def get_ticket_ref(db: Session, ref: str) -> Ticket | None:
    stmt = select(Ticket).options(*_ticket_load()).where((Ticket.ticket_no == ref) | (Ticket.id == ref))
    return db.scalar(stmt)


def get_ticket_or_404(db: Session, ref: str, *, customer_id: str | None = None) -> Ticket:
    ticket = get_ticket_ref(db, ref)
    if ticket is None or (customer_id is not None and ticket.customer_id != customer_id):
        raise not_found("工单不存在")
    return ticket


def next_ticket_no(db: Session, at: str) -> str:
    date_part = f"{at[2:4]}{at[5:7]}{at[8:10]}"
    prefix = f"AS-{date_part}-"
    rows = db.scalars(select(Ticket.ticket_no).where(Ticket.ticket_no.like(f"{prefix}%"))).all()
    max_seq = 0
    for ticket_no in rows:
        suffix = ticket_no[len(prefix) :]
        if suffix.isdigit():
            max_seq = max(max_seq, int(suffix))
    return f"{prefix}{max_seq + 1:03d}"


def _new_ticket_id(db: Session) -> str:
    for _ in range(10):
        candidate = f"tk-{uuid.uuid4().hex[:6]}"
        if db.get(Ticket, candidate) is None:
            return candidate
    return f"tk-{uuid.uuid4().hex[:10]}"


def _message_row(message: dict, seq: int, *, fresh_id: bool = False) -> TicketMessage:
    message_id = None if fresh_id else message.get("id")
    return TicketMessage(
        id=message_id or f"m-{uuid.uuid4().hex[:12]}",
        seq=seq,
        role=message["role"],
        content=message["content"],
        at=message["at"],
        status=message.get("status"),
        intent=message.get("intent"),
        blocks=message.get("blocks") or None,
        citations=message.get("citations") or None,
        traces=message.get("traces") or None,
        choice_set=message.get("choiceSet"),
        selected_choice=message.get("selectedChoice"),
        author_name=message.get("authorName"),
    )


def find_open_by_idempotency(
    db: Session, *, customer_id: str, idempotency_key: str | None, exclude_status: str = "已解决"
) -> Ticket | None:
    if not idempotency_key:
        return None
    return db.scalar(
        select(Ticket)
        .options(*_ticket_load())
        .where(
            Ticket.customer_id == customer_id,
            Ticket.idempotency_key == idempotency_key,
            Ticket.status != exclude_status,
        )
        .order_by(Ticket.created_at.desc())
        .limit(1)
    )


def create_ticket(
    db: Session,
    *,
    customer_id: str,
    title: str,
    intent: str,
    priority: str,
    order_id: str | None,
    summary: dict,
    handoff: bool,
    handoff_reason: str | None,
    idempotency_key: str | None,
    tags: list[str],
    eligibility: dict | None = None,
    messages: list[dict] | None = None,
    origin: str = "chat",
    status: str = "待处理",
    assigned_to: str | None = None,
    unread: bool = True,
    created_at: str | None = None,
    actor: str = "系统",
    write_audit: bool = False,
) -> tuple[Ticket, bool]:
    if idempotency_key:
        existing = find_open_by_idempotency(db, customer_id=customer_id, idempotency_key=idempotency_key)
        if existing is not None:
            return existing, False

    customer = db.get(Customer, customer_id)
    if customer is None:
        raise not_found("客户不存在")
    if priority not in PRIORITIES:
        priority = "普通"
    created = created_at or now_iso()
    ticket = Ticket(
        id=_new_ticket_id(db),
        ticket_no=next_ticket_no(db, created),
        customer_id=customer.id,
        customer_name=customer.name,
        customer_tint=customer.tint,
        title=title.strip()[:160] or "售后咨询",
        intent=intent,
        priority=priority,
        status=status,
        channel="在线客服",
        created_at=created,
        updated_at=created,
        assigned_to=assigned_to,
        handoff=handoff,
        handoff_reason=handoff_reason,
        unread=unread,
        order_id=order_id,
        summary_need=summary.get("need", ""),
        summary_confirmed=list(summary.get("confirmed") or []),
        summary_missing=list(summary.get("missing") or []),
        summary_next=summary.get("next", ""),
        eligibility=eligibility,
        tags=list(tags or []),
        sla_due_at=add_minutes(created, SLA_MINUTES.get(priority, 120)),
        resolved_at=None,
        idempotency_key=idempotency_key,
        origin=origin,
    )
    for seq, message in enumerate(messages or []):
        # A ticket owns its own message rows: ids are always fresh so the same
        # conversation snapshot can be attached to a new ticket without PK clashes.
        ticket.messages.append(_message_row(message, seq, fresh_id=True))
    db.add(ticket)
    db.flush()
    if write_audit:
        audit_service.record_audit(
            db,
            actor=actor,
            tool="create_after_sales_ticket",
            target=f"{ticket.ticket_no} · {ticket.priority}",
            summary=f"{ticket.title}，幂等键 {idempotency_key or '—'}，首响应时限 {SLA_MINUTES.get(ticket.priority, 120)} 分钟",
            kind="handoff" if handoff else "tool",
            risk="中",
        )
    return ticket, True


def append_message(db: Session, ticket: Ticket, message: dict) -> TicketMessage:
    next_seq = max((item.seq for item in ticket.messages), default=-1) + 1
    row = _message_row(message, next_seq)
    ticket.messages.append(row)
    ticket.updated_at = message["at"]
    db.flush()
    return row


def append_system_message(db: Session, ticket: Ticket, content: str, at: str | None = None) -> TicketMessage:
    moment = at or now_iso()
    return append_message(
        db,
        ticket,
        {"id": f"m-{uuid.uuid4().hex[:12]}", "role": "system", "at": moment, "content": content},
    )


def mark_read(db: Session, ticket: Ticket) -> Ticket:
    if ticket.unread:
        ticket.unread = False
        db.flush()
    return ticket


def take_over(db: Session, ticket: Ticket, agent_name: str) -> Ticket:
    if ticket.status == "已解决":
        raise conflict("ticket_resolved", "工单已解决，请先重新打开再接管")
    if ticket.assigned_to == agent_name and ticket.status == "处理中":
        if ticket.unread:
            ticket.unread = False
            db.flush()
        return ticket
    if ticket.assigned_to and ticket.assigned_to != agent_name:
        raise conflict("already_assigned", f"该工单已由 {ticket.assigned_to} 接管")
    now = now_iso()
    ticket.assigned_to = agent_name
    ticket.status = "处理中"
    ticket.unread = False
    ticket.updated_at = now
    append_system_message(db, ticket, f"客服 {agent_name} 已接管会话，Agent 自动回复已暂停。", at=now)
    audit_service.record_audit(
        db,
        actor=f"客服 {agent_name}",
        tool="handoff_accept",
        target=ticket.ticket_no,
        summary=f"客服接管会话，工单由「{ticket.status}」进入人工处理",
        kind="handoff",
        risk="低",
    )
    db.flush()
    return ticket


def reply_as_agent(db: Session, ticket: Ticket, agent_name: str, content: str) -> Ticket:
    text = content.strip()
    if not text:
        raise api_error(422, "empty_reply", "回复内容不能为空")
    if ticket.status == "已解决":
        raise conflict("ticket_resolved", "工单已解决，请重新打开后再回复")
    if ticket.assigned_to != agent_name:
        raise forbidden("请先接管该工单后再回复")
    now = now_iso()
    append_message(
        db,
        ticket,
        {"id": f"m-{uuid.uuid4().hex[:12]}", "role": "agent", "at": now, "content": text, "authorName": agent_name},
    )
    if ticket.status == "待处理":
        ticket.status = "处理中"
    ticket.unread = False
    ticket.updated_at = now
    db.flush()
    return ticket


def add_note(db: Session, ticket: Ticket, author: str, text: str) -> Ticket:
    note_text = text.strip()
    if not note_text:
        raise api_error(422, "empty_note", "备注内容不能为空")
    now = now_iso()
    next_seq = max((note.seq for note in ticket.notes), default=-1) + 1
    ticket.notes.append(
        TicketNote(id=f"n-{uuid.uuid4().hex[:10]}", seq=next_seq, author=author, at=now, text=note_text)
    )
    ticket.updated_at = now
    db.flush()
    return ticket


def resolve_ticket(db: Session, ticket: Ticket, actor_name: str) -> Ticket:
    if ticket.status == "已解决":
        return ticket
    now = now_iso()
    ticket.status = "已解决"
    ticket.resolved_at = now
    ticket.updated_at = now
    ticket.unread = False
    append_system_message(db, ticket, f"工单已由客服 {ticket.assigned_to or actor_name} 标记为解决。", at=now)
    audit_service.record_audit(
        db,
        actor=f"客服 {actor_name}",
        tool="resolve_ticket",
        target=ticket.ticket_no,
        summary="工单标记为已解决，处理结果同步至顾客端",
        kind="handoff",
        risk="低",
    )
    db.flush()
    return ticket


def reopen_ticket(db: Session, ticket: Ticket, actor_name: str) -> Ticket:
    if ticket.status != "已解决":
        raise conflict("ticket_not_resolved", "只有已解决的工单可以重新打开")
    now = now_iso()
    ticket.status = "处理中"
    ticket.resolved_at = None
    ticket.updated_at = now
    if not ticket.assigned_to:
        ticket.assigned_to = actor_name
    append_system_message(db, ticket, f"工单已重新打开，由客服 {ticket.assigned_to} 继续跟进。", at=now)
    db.flush()
    return ticket


def ticket_age_minutes(ticket: Ticket, now: str | None = None) -> int:
    reference = parse_iso(now) if now else parse_iso(now_iso())
    return round((reference - parse_iso(ticket.created_at)).total_seconds() / 60)


def count_open(db: Session) -> int:
    return int(db.scalar(select(func.count()).select_from(Ticket).where(Ticket.status != "已解决")) or 0)


def normalize_ticket_no(text: str) -> str | None:
    matched = re.search(r"AS-\d{6}-\d{3}", text, re.IGNORECASE)
    return matched.group(0).upper() if matched else None


__all__ = [
    "SLA_MINUTES",
    "add_note",
    "append_message",
    "append_system_message",
    "create_ticket",
    "find_open_by_idempotency",
    "get_ticket_or_404",
    "get_ticket_ref",
    "list_tickets",
    "mark_read",
    "reopen_ticket",
    "reply_as_agent",
    "resolve_ticket",
    "serialize_ticket",
    "serialize_tickets",
    "take_over",
]
