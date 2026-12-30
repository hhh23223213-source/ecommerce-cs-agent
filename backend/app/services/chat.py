"""Chat session orchestration: persistence, controlled agent flow, LLM composition."""

from __future__ import annotations

import re
import uuid

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from ..agent import compose
from ..agent.data import TicketData
from ..agent.flow import FlowContext, run_agent_flow
from ..agent.intent import is_prompt_injection, parse_pending_answer
from ..agent.llm import get_llm
from ..agent.understand import understand_intent
from ..core.clock import add_minutes, now_iso
from ..core.errors import api_error, conflict, not_found
from ..models import (
    Conversation,
    ConversationMessage,
    Customer,
    Ticket,
    ToolTrace,
)
from ..rag.embeddings import EmbeddingService
from . import audit as audit_service
from . import knowledge as knowledge_service
from . import orders as orders_service
from . import rules as rules_service
from . import tickets as tickets_service
from .serializers import serialize_message, serialize_ticket

GREETING = "你好，我是栖岸优选的售后助手澄舟。你可以直接描述问题，例如「耳机拆封了还能退吗」「我的双肩包到哪了」，或者告诉我订单里的商品名称。"

_DECLINE_RE = re.compile(r"先不|暂不|不申请|不用了|算了|再考虑")
_APPLY_RE = re.compile(r"申请|提交|确认|可以|好的|要退|要换|办理|帮我退|帮我换|^好$|^行$")

_embeddings_singleton: EmbeddingService | None = None


def get_embeddings() -> EmbeddingService:
    global _embeddings_singleton
    llm = get_llm()
    if _embeddings_singleton is None or _embeddings_singleton.llm is not llm:
        _embeddings_singleton = EmbeddingService(llm)
    return _embeddings_singleton


def fresh_state() -> dict:
    return {"pending": None, "readyToApply": None, "pendingAction": None, "contextOrderId": None}


def _new_id(prefix: str) -> str:
    return f"{prefix}-{uuid.uuid4().hex[:12]}"


def _next_seq(items) -> int:
    return max((item.seq for item in items), default=-1) + 1


def _append_conversation_message(db: Session, conversation: Conversation, message: dict) -> ConversationMessage:
    row = ConversationMessage(
        id=message.get("id") or _new_id("m"),
        seq=_next_seq(conversation.messages),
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
    conversation.messages.append(row)
    conversation.updated_at = message["at"]
    db.flush()
    return row


def create_conversation(db: Session, customer: Customer, *, greeting: bool = True) -> Conversation:
    db.execute(
        update(Conversation)
        .where(Conversation.customer_id == customer.id, Conversation.active.is_(True))
        .values(active=False)
    )
    now = now_iso()
    conversation = Conversation(
        id=f"cv-{uuid.uuid4().hex[:10]}",
        customer_id=customer.id,
        status="active",
        active=True,
        ticket_id=None,
        state=fresh_state(),
        created_at=now,
        updated_at=now,
    )
    db.add(conversation)
    db.flush()
    if greeting:
        _append_conversation_message(
            db, conversation, {"id": _new_id("m"), "role": "assistant", "at": now, "content": GREETING}
        )
    db.flush()
    return conversation


def get_active_conversation(db: Session, customer: Customer) -> Conversation:
    conversation = db.scalar(
        select(Conversation)
        .where(Conversation.customer_id == customer.id, Conversation.active.is_(True))
        .order_by(Conversation.created_at.desc())
        .limit(1)
    )
    if conversation is None:
        conversation = create_conversation(db, customer)
        db.commit()
    return conversation


def get_conversation_for_customer(db: Session, customer: Customer, conversation_id: str) -> Conversation:
    conversation = db.get(Conversation, conversation_id)
    if conversation is None or conversation.customer_id != customer.id:
        raise not_found("会话不存在")
    return conversation


def _linked_ticket(db: Session, conversation: Conversation) -> Ticket | None:
    if not conversation.ticket_id:
        return None
    return db.get(Ticket, conversation.ticket_id)


def conversation_mode(db: Session, conversation: Conversation, ticket: Ticket | None = None) -> str:
    target = ticket if ticket is not None else _linked_ticket(db, conversation)
    if target is None:
        return "agent"
    if target.status == "已解决":
        return "resolved"
    if target.assigned_to:
        return "human"
    if target.handoff:
        return "handoff"
    return "agent"


def serialize_state(conversation: Conversation) -> dict:
    state = conversation.state or {}
    return {
        "ticketId": conversation.ticket_id,
        "pending": state.get("pending"),
        "readyToApply": state.get("readyToApply"),
        "pendingAction": state.get("pendingAction"),
        "contextOrderId": state.get("contextOrderId"),
    }


def conversation_payload(db: Session, conversation: Conversation, *, ticket: Ticket | None = None) -> dict:
    linked = ticket if ticket is not None else _linked_ticket(db, conversation)
    messages = linked.messages if linked is not None else conversation.messages
    return {
        "conversationId": conversation.id,
        "session": serialize_state(conversation),
        "mode": conversation_mode(db, conversation, linked),
        "messages": [serialize_message(message) for message in messages],
        "ticket": serialize_ticket(linked, include_notes=False) if linked is not None else None,
    }


def active_payload(db: Session, customer: Customer) -> dict:
    conversation = get_active_conversation(db, customer)
    return conversation_payload(db, conversation)


def reset_active_session(db: Session, customer: Customer) -> dict:
    conversation = create_conversation(db, customer)
    db.commit()
    return conversation_payload(db, conversation)


def _should_understand(session: dict, text: str, forced_intent: str | None, forced_order_id: str | None) -> bool:
    if forced_intent or forced_order_id:
        return False
    trimmed = text.strip()
    if is_prompt_injection(trimmed):
        return False
    pending = session.get("pending")
    if pending and parse_pending_answer(pending.get("need", "activation"), trimmed):
        return False
    ready = session.get("readyToApply")
    if ready and (_DECLINE_RE.search(trimmed) or _APPLY_RE.search(trimmed)):
        return False
    return True


def _fill_blocks(blocks: list[dict], ticket_no: str | None) -> list[dict]:
    if not ticket_no:
        return blocks
    filled: list[dict] = []
    for block in blocks:
        if block.get("type") in ("ticket", "handoff") and block.get("ticketNo") == "__NEW__":
            filled.append({**block, "ticketNo": ticket_no})
        else:
            filled.append(block)
    return filled


def _fill_ticket_placeholder(text: str, ticket_no: str) -> str:
    return text.replace("AS-__NEW__", ticket_no).replace("__NEW__", ticket_no)


def _fill_traces(traces: list[dict], ticket_no: str | None) -> list[dict]:
    if not ticket_no:
        return traces
    return [
        {
            **trace,
            "input": _fill_ticket_placeholder(str(trace.get("input", "")), ticket_no),
            "output": _fill_ticket_placeholder(str(trace.get("output", "")), ticket_no),
        }
        for trace in traces
    ]


def _mark_choices_resolved(messages, label: str) -> None:
    for message in reversed(messages):
        if message.role == "assistant" and message.choice_set and not message.selected_choice:
            message.selected_choice = label[:64]
            break


def send_message(
    db: Session,
    *,
    customer: Customer,
    conversation_id: str,
    text: str,
    selected_choice_label: str | None = None,
    forced_intent: str | None = None,
    forced_order_id: str | None = None,
) -> dict:
    trimmed = text.strip()
    if not trimmed:
        raise api_error(422, "empty_message", "消息内容不能为空")
    if len(trimmed) > 1000:
        raise api_error(422, "message_too_long", "消息过长，请控制在 1000 字以内")

    conversation = get_conversation_for_customer(db, customer, conversation_id)
    linked_ticket = _linked_ticket(db, conversation)
    mode_before = conversation_mode(db, conversation, linked_ticket)
    if mode_before == "resolved":
        raise conflict("conversation_resolved", "本次会话已解决，请开始新的会话")

    now = now_iso()
    _mark_choices_resolved(linked_ticket.messages if linked_ticket is not None else conversation.messages, selected_choice_label or trimmed)

    user_message = {"id": _new_id("m"), "role": "customer", "at": now, "content": trimmed}
    if linked_ticket is not None:
        user_row = tickets_service.append_message(db, linked_ticket, user_message)
        linked_ticket.unread = True
        linked_ticket.updated_at = now
        conversation.updated_at = now
    else:
        user_row = _append_conversation_message(db, conversation, user_message)

    # A human owns the thread (or is queued): messages simply wait for the human, no bot reply.
    if mode_before in ("handoff", "human"):
        db.commit()
        payload = conversation_payload(db, conversation, ticket=linked_ticket)
        return {**payload, "userMessage": serialize_message(user_row), "assistantMessage": None, "createdTicket": False}

    snapshot_source = linked_ticket.messages if linked_ticket is not None else conversation.messages
    snapshot = [serialize_message(message) for message in snapshot_source]

    session_state = dict(conversation.state or fresh_state())
    customer_orders = orders_service.load_order_data(db, customer_id=customer.id)
    all_nos = orders_service.all_order_nos(db)
    own_tickets = [
        TicketData(
            id=ticket.id,
            ticket_no=ticket.ticket_no,
            customer_id=ticket.customer_id,
            title=ticket.title,
            intent=ticket.intent,
            priority=ticket.priority,
            status=ticket.status,
            order_id=ticket.order_id,
            idempotency_key=ticket.idempotency_key,
            handoff=ticket.handoff,
        )
        for ticket in tickets_service.list_tickets(db, customer_id=customer.id)
    ]
    chunks = knowledge_service.load_chunks(db, effective_only=True)
    rules = rules_service.load_rule_data(db)
    llm = get_llm()
    embeddings = get_embeddings()

    intent_hint = None
    if llm.enabled and _should_understand(session_state, trimmed, forced_intent, forced_order_id):
        understanding = understand_intent(trimmed, llm)
        intent_hint = {
            "intent": understanding.intent,
            "afterSalesType": understanding.after_sales_type,
            "source": understanding.source,
        }

    ctx = FlowContext(
        text=trimmed,
        session=session_state,
        customer_id=customer.id,
        customer_name=customer.name,
        customer_orders=customer_orders,
        all_order_nos=all_nos,
        tickets=own_tickets,
        chunks=chunks,
        rules=rules,
        now=now,
        forced_intent=forced_intent,
        forced_order_id=forced_order_id,
        intent_hint=intent_hint,
        embed_query=embeddings.embed_query if llm.enabled else None,
    )
    outcome = run_agent_flow(ctx)

    if outcome.audit:
        audit_service.record_audit(
            db,
            actor=f"会话 {customer.id}",
            tool=outcome.audit["tool"],
            target=outcome.audit["target"],
            summary=outcome.audit["summary"],
            status="已拒绝",
            duration_ms=9,
            risk="高",
            kind="security",
            at=now,
        )

    # ---------- persist ticket (idempotent) ----------
    ticket = linked_ticket
    created_ticket = False
    escalated = False
    draft = outcome.ticket_draft
    if draft and linked_ticket is not None and linked_ticket.status != "已解决":
        # A conversation that already owns an open ticket escalates that ticket when
        # the customer asks for a human, instead of piling up a duplicate ticket.
        if draft["handoff"] and not linked_ticket.handoff and draft["intent"] == "HUMAN_HANDOFF":
            ticket = linked_ticket
            escalated = True
            ticket.handoff = True
            ticket.handoff_reason = draft.get("handoffReason")
            if ticket.priority == "普通":
                ticket.priority = draft["priority"]
                ticket.sla_due_at = add_minutes(
                    ticket.created_at, tickets_service.SLA_MINUTES.get(draft["priority"], 120)
                )
            ticket.updated_at = now
    elif draft:
        ticket, created_ticket = tickets_service.create_ticket(
            db,
            customer_id=customer.id,
            title=draft["title"],
            intent=draft["intent"],
            priority=draft["priority"],
            order_id=draft.get("orderId"),
            summary=draft["summary"],
            handoff=bool(draft["handoff"]),
            handoff_reason=draft.get("handoffReason"),
            idempotency_key=draft.get("idempotencyKey"),
            tags=draft.get("tags") or [],
            eligibility=outcome.ticket_eligibility,
            messages=snapshot,
            origin="chat",
            unread=True,
            created_at=now,
        )
        conversation.ticket_id = ticket.id
        if not created_ticket:
            # Idempotent hit on an existing open ticket: make sure the human sees the
            # customer's latest message, even when it was written to another thread.
            same_thread = linked_ticket is not None and linked_ticket.id == ticket.id
            if not same_thread:
                dup = any(
                    message.role == "customer" and message.content == trimmed and message.at == now
                    for message in ticket.messages
                )
                if not dup:
                    tickets_service.append_message(db, ticket, {**serialize_message(user_row), "id": _new_id("m")})

    ticket_no = ticket.ticket_no if ticket is not None else None
    reply_text = outcome.reply.replace("{ticketNo}", ticket_no) if ticket_no else outcome.reply
    blocks = _fill_blocks(outcome.blocks, ticket_no)
    traces = _fill_traces(outcome.traces, ticket_no)
    assistant_at = now_iso()

    # ---------- grounded LLM rewrite (only rephrases, never decides) ----------
    llm_trace = None
    if llm.enabled and outcome.audit is None and outcome.intent != "OTHER" and reply_text:
        compose_result = compose.compose_reply(
            compose.ComposeInput(
                draft=reply_text,
                intent=outcome.intent,
                status=outcome.status,
                user_text=trimmed,
                customer_name=customer.name,
                citations=outcome.citations,
            ),
            llm,
        )
        draft_length = len(reply_text)
        if compose_result.used_llm:
            reply_text = compose_result.text
        llm_trace = {
            "id": _new_id("tr"),
            "tool": "llm_generate",
            "label": f"生成回复（{llm.model}）",
            "input": f"intent={outcome.intent} · model={llm.model} · draft={draft_length}字",
            "output": (
                f"采用模型改写 · {len(reply_text)} 字"
                if compose_result.used_llm
                else f"回退规则模板 · {compose_result.fallback_reason}"
            ),
            "status": "ok" if compose_result.used_llm else "failed",
            "durationMs": compose_result.duration_ms,
            "at": assistant_at,
            "risk": "低",
        }
        traces = [*traces, llm_trace]

    assistant_message: dict = {
        "id": _new_id("m"),
        "role": "assistant",
        "at": assistant_at,
        "content": reply_text,
        "status": outcome.status,
        "intent": outcome.intent,
    }
    if blocks:
        assistant_message["blocks"] = blocks
    if outcome.citations:
        assistant_message["citations"] = outcome.citations
    if traces:
        assistant_message["traces"] = traces
    if outcome.choice_set:
        assistant_message["choiceSet"] = outcome.choice_set

    if ticket is not None:
        tickets_service.append_message(db, ticket, assistant_message)
        if created_ticket and not ticket.handoff and not ticket.assigned_to:
            ticket.unread = False
        ticket.updated_at = assistant_at
    else:
        _append_conversation_message(db, conversation, assistant_message)

    # ---------- conversation state ----------
    conversation.state = {
        "pending": outcome.next_pending,
        "readyToApply": outcome.ready_to_apply,
        "pendingAction": outcome.pending_action,
        "contextOrderId": outcome.context_order_id,
    }
    conversation.updated_at = assistant_at
    conversation.status = conversation_mode(db, conversation, ticket)

    # ---------- trace log + audit ----------
    for trace in traces:
        db.add(
            ToolTrace(
                id=_new_id("tt"),
                conversation_id=conversation.id,
                ticket_id=ticket.id if ticket is not None else None,
                message_id=assistant_message["id"],
                tool=trace.get("tool", ""),
                label=trace.get("label", ""),
                input_summary=str(trace.get("input", ""))[:500],
                output_summary=str(trace.get("output", ""))[:500],
                status=trace.get("status", "ok"),
                duration_ms=int(trace.get("durationMs", 0)),
                risk=trace.get("risk", "低"),
                at=trace.get("at") or assistant_at,
            )
        )
        tool_name = trace.get("tool")
        if tool_name == "create_after_sales_ticket":
            if escalated and ticket is not None:
                target = f"{ticket_no} · {ticket.priority}"
                summary = "同会话已有进行中的工单，已就地升级为人工处理，未重复建单"
            elif created_ticket and draft:
                target = f"{ticket_no} · {draft['priority']}"
                summary = (
                    f"{draft['title']}，幂等键 {draft.get('idempotencyKey') or '—'}，"
                    f"首响应时限 {tickets_service.SLA_MINUTES.get(draft['priority'], 120)} 分钟"
                )
            else:
                target = f"{ticket_no or '—'} · 幂等命中"
                summary = "相同幂等键的未关闭工单已存在，未重复创建"
            audit_service.record_audit(
                db,
                actor=f"会话 {customer.id}",
                tool=tool_name,
                target=target,
                summary=summary,
                duration_ms=int(trace.get("durationMs", 0)),
                risk="中",
                kind="tool",
                at=assistant_at,
            )
        elif tool_name == "handoff_to_human":
            audit_service.record_audit(
                db,
                actor=f"会话 {customer.id}",
                tool=tool_name,
                target=f"{ticket_no or '—'} · {(ticket.handoff_reason if ticket else None) or '人工接管'}",
                summary="已进入人工队列，排队第 1 位；附带交接摘要、工具轨迹与政策依据",
                duration_ms=int(trace.get("durationMs", 0)),
                risk="中",
                kind="handoff",
                at=assistant_at,
            )
        elif tool_name == "check_after_sales_eligibility":
            audit_service.record_audit(
                db,
                actor=f"会话 {customer.id}",
                tool=tool_name,
                target=str(trace.get("input", ""))[:120],
                summary=f"规则引擎返回 {trace.get('output', '')}（耗时 {trace.get('durationMs', 0)} ms）",
                duration_ms=int(trace.get("durationMs", 0)),
                risk="中",
                kind="tool",
                at=assistant_at,
            )

    knowledge_service.increment_usage(db, outcome.citations)
    db.commit()

    payload = conversation_payload(db, conversation, ticket=ticket)
    return {
        **payload,
        "userMessage": serialize_message(user_row),
        "assistantMessage": assistant_message,
        "createdTicket": created_ticket,
    }
