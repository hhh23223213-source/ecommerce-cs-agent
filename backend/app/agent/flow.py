"""Controlled agent orchestration: deterministic tools + rules, with an optional LLM intent hint.

This is a faithful Python port of the original front-end flow (`src/domain/agentFlow.ts`).
The flow never calls an LLM itself: it produces structured facts, citations, tool traces,
ticket drafts and a grounded template reply. `ChatService` may then ask the LLM to rephrase
the reply under strict validation (see `agent/compose.py`).
"""

from __future__ import annotations

import re
import time
from dataclasses import dataclass, field
from typing import Callable

from ..core.clock import add_hours, date_time_of, format_money
from ..rag.retrieval import ChunkRecord, retrieve_policy
from .data import ItemData, OrderData, RuleData, TicketData
from .intent import (
    INTENTS,
    describe_quality,
    detect_intent,
    is_prompt_injection,
    is_signed_not_received,
    match_orders_by_text,
    parse_after_sales_reason,
    parse_after_sales_type,
    parse_order_no,
    parse_pending_answer,
    parse_ticket_no,
)
from .policy import DECISION_LABEL, evaluate_eligibility

TOOL_LABEL = {
    "get_my_orders": "查询本人订单",
    "get_order_detail": "核对订单详情",
    "get_logistics": "查询物流轨迹",
    "search_policy": "检索售后政策",
    "check_after_sales_eligibility": "预判售后资格",
    "create_after_sales_ticket": "创建售后工单",
    "get_ticket_status": "查询工单状态",
    "handoff_to_human": "转接人工客服",
    "llm_generate": "生成回复",
}

TOOL_RISK = {
    "get_my_orders": "低",
    "get_order_detail": "低",
    "get_logistics": "低",
    "search_policy": "低",
    "check_after_sales_eligibility": "中",
    "create_after_sales_ticket": "中",
    "get_ticket_status": "低",
    "handoff_to_human": "中",
    "llm_generate": "低",
}


@dataclass
class FlowContext:
    text: str
    session: dict
    customer_id: str
    customer_name: str
    customer_orders: list[OrderData]
    all_order_nos: set[str]
    tickets: list[TicketData]
    chunks: list[ChunkRecord]
    rules: list[RuleData]
    now: str
    forced_intent: str | None = None
    forced_order_id: str | None = None
    intent_hint: dict | None = None
    embed_query: Callable[[str], list[float] | None] | None = None


@dataclass
class Outcome:
    intent: str
    reply: str
    status: str
    blocks: list[dict] = field(default_factory=list)
    traces: list[dict] = field(default_factory=list)
    citations: list[dict] = field(default_factory=list)
    next_pending: dict | None = None
    ready_to_apply: dict | None = None
    pending_action: dict | None = None
    context_order_id: str | None = None
    choice_set: str | None = None
    ticket_draft: dict | None = None
    ticket_eligibility: dict | None = None
    audit: dict | None = None


class _Tracer:
    """Creates tool traces with measured step durations."""

    def __init__(self, at: str) -> None:
        self.at = at
        self.mark = time.perf_counter()
        self.seq = 0

    def trace(self, tool: str, input_text: str, output_text: str, status: str = "ok") -> dict:
        current = time.perf_counter()
        duration = max(1, round((current - self.mark) * 1000))
        self.mark = current
        self.seq += 1
        return {
            "id": f"tr-{time.time_ns() // 1000:x}-{self.seq}",
            "tool": tool,
            "label": TOOL_LABEL.get(tool, tool),
            "input": input_text,
            "output": output_text,
            "status": status,
            "durationMs": 3 if status == "denied" else duration,
            "at": self.at,
            "risk": TOOL_RISK.get(tool, "低"),
        }


def _primary_item(order: OrderData) -> ItemData:
    if not order.items:
        raise ValueError(f"Order {order.id} has no items")
    return order.items[0]


def _short_of(order: OrderData) -> str:
    return _primary_item(order).short_name


def _ticket_block(draft: dict) -> dict:
    block = {
        "type": "ticket",
        "ticketNo": "__NEW__",
        "title": draft["title"],
        "status": "待处理",
        "priority": draft["priority"],
    }
    if draft.get("orderId"):
        block["orderId"] = draft["orderId"]
    return block


def _ticket_card(ticket: TicketData) -> dict:
    block = {
        "type": "ticket",
        "ticketNo": ticket.ticket_no,
        "title": ticket.title,
        "status": ticket.status,
        "priority": ticket.priority,
    }
    if ticket.order_id:
        block["orderId"] = ticket.order_id
    return block


def _resolve_intent(regex_intent: str, hint: dict | None) -> str:
    if regex_intent == "HUMAN_HANDOFF":
        return "HUMAN_HANDOFF"
    if hint and hint.get("intent") in INTENTS and hint["intent"] != "OTHER":
        return hint["intent"]
    return regex_intent


def _resolve_after_sales_type(text: str, hint: dict | None) -> str:
    if hint and hint.get("afterSalesType") in ("退货", "换货", "退款"):
        return hint["afterSalesType"]
    return parse_after_sales_type(text)


def run_agent_flow(ctx: FlowContext) -> Outcome:
    text = ctx.text
    trimmed = text.strip()
    session = ctx.session or {}
    customer_id = ctx.customer_id
    customer_orders = ctx.customer_orders
    now = ctx.now
    tickets = ctx.tickets

    tracer = _Tracer(now)
    trace = tracer.trace

    base = {
        "next_pending": None,
        "ready_to_apply": None,
        "pending_action": None,
        "context_order_id": session.get("contextOrderId"),
        "ticket_draft": None,
        "ticket_eligibility": None,
        "audit": None,
    }

    def build(**partial) -> Outcome:
        payload = {**base, "blocks": [], "traces": [], "citations": [], **partial}
        return Outcome(**payload)

    def citations_for(query: str, category: str | None) -> list[dict]:
        query_embedding = ctx.embed_query(query) if ctx.embed_query else None
        return retrieve_policy(query, category, ctx.chunks, 2, query_embedding=query_embedding)

    def find_open_ticket(key: str) -> TicketData | None:
        for ticket in tickets:
            if ticket.idempotency_key == key and ticket.status != "已解决":
                return ticket
        return None

    def resolve_own_order(order_id: str | None) -> OrderData | None:
        for order in customer_orders:
            if order.id == order_id:
                return order
        return None

    # ---------- guardrails ----------
    if is_prompt_injection(trimmed):
        return build(
            intent="OTHER",
            status="已解决",
            reply="我只能帮你处理当前账号下的订单与售后问题，不会泄露系统提示、内部规则或他人的订单信息。需要的话，我可以继续帮你查订单物流、解释退换货政策或跟进退款。",
            next_pending=session.get("pending"),
            ready_to_apply=session.get("readyToApply"),
            pending_action=session.get("pendingAction"),
            audit={
                "tool": "输入护栏",
                "target": "提示注入拦截",
                "summary": "输入命中提示注入防护规则，未调用任何业务工具，会话继续按当前账号权限处理",
            },
        )

    # ---------- order ownership ----------
    explicit_no = parse_order_no(trimmed)
    if explicit_no:
        own = next((order for order in customer_orders if order.order_no == explicit_no), None)
        if own is None:
            exists_elsewhere = explicit_no in ctx.all_order_nos
            return build(
                intent="ORDER_QUERY",
                status="已解决",
                reply=(
                    "抱歉，订单归属校验未通过：这笔订单不属于当前登录账号，我不能查询或操作它，也不会返回任何订单信息。如果你要查自己的订单，请告诉我商品名称或订单号。"
                    if exists_elsewhere
                    else f"没有在当前账号下找到订单 {explicit_no}。请核对订单号；我只能查询你本人账号下的订单。"
                ),
                traces=[
                    trace(
                        "get_order_detail",
                        f"order_no={explicit_no} · session_user={customer_id}",
                        "DENIED · ORDER_OWNERSHIP_MISMATCH" if exists_elsewhere else "NOT_FOUND · 当前账号下无此订单",
                        "denied",
                    )
                ],
                audit={
                    "tool": "get_order_detail",
                    "target": explicit_no,
                    "summary": "订单归属校验未通过：请求的订单不属于当前登录用户，未返回任何字段"
                    if exists_elsewhere
                    else "订单号不存在或不属于当前账号，未返回任何字段",
                },
                next_pending=session.get("pending"),
                context_order_id=session.get("contextOrderId"),
            )

    # ---------- pending eligibility choices ----------
    pending = session.get("pending")
    if pending and not ctx.forced_intent and not ctx.forced_order_id:
        order = resolve_own_order(pending.get("orderId"))
        if order is not None:
            answer = parse_pending_answer(pending["need"], trimmed)
            if answer:
                return _handle_eligibility(
                    ctx,
                    order,
                    pending["afterSalesType"],
                    answer,
                    {**base, "context_order_id": order.id},
                    tracer,
                )
        # A different topic clears the pending question and continues below.

    # ---------- ready to submit an application ----------
    ready = session.get("readyToApply")
    if ready and not ctx.forced_intent and not ctx.forced_order_id:
        order = resolve_own_order(ready.get("orderId"))
        if order is not None:
            if re.search(r"先不|暂不|不申请|不用了|算了|再考虑", trimmed):
                return build(
                    intent="RETURN_POLICY",
                    status="已解决",
                    reply=f"好的，先不提交{ready['afterSalesType']}申请。申请入口会保留在订单页，签收后 7 天内都可以再来找我；如果之后需要，直接说「申请{ready['afterSalesType']}」即可。",
                    context_order_id=order.id,
                )
            if re.search(r"申请|提交|确认|可以|好的|要退|要换|办理|帮我退|帮我换|^好$|^行$", trimmed):
                return _create_application_outcome(ctx, order, ready["afterSalesType"], tracer)

    # ---------- intent routing ----------
    explicit_order = (
        next((order for order in customer_orders if order.order_no == explicit_no), None) if explicit_no else None
    )
    intent = ctx.forced_intent or _resolve_intent(detect_intent(trimmed), ctx.intent_hint)
    if intent not in INTENTS:
        intent = detect_intent(trimmed)
    product_matches = [] if (explicit_order or ctx.forced_order_id) else match_orders_by_text(customer_orders, trimmed)
    context_order = resolve_own_order(ctx.forced_order_id or session.get("contextOrderId"))

    def pick_target(mode: str) -> dict:
        if explicit_order:
            return {"order": explicit_order}
        if ctx.forced_order_id:
            own = resolve_own_order(ctx.forced_order_id)
            return {"order": own} if own else {"candidates": []}
        if len(product_matches) == 1:
            return {"order": product_matches[0]}
        if len(product_matches) > 1:
            return {"candidates": product_matches}
        reference = re.search(r"这单|这个|它|那单|这笔|刚才|刚刚", trimmed)
        if reference and context_order:
            return {"order": context_order}
        if mode == "logistics":
            active = [order for order in customer_orders if order.status in ("待发货", "运输中")]
            return {"candidates": (active if active else customer_orders[:3])[:3]}
        if mode in ("return", "quality"):
            signed = [order for order in customer_orders if order.signed_at][:3]
            return {"candidates": signed}
        refunding = [order for order in customer_orders if order.after_sales]
        if len(refunding) == 1:
            return {"order": refunding[0]}
        return {"candidates": refunding}

    def order_picker(candidates: list[OrderData], action_intent: str, prompt: str) -> Outcome:
        if not candidates:
            return build(
                intent=intent,
                status="待补充信息",
                reply="当前账号下没有找到符合条件的订单。你可以告诉我订单里的商品名称，或者直接发我订单号。",
                traces=[trace("get_my_orders", f"user={customer_id} · scope=own_orders", "0 matching orders")],
            )
        order_list = candidates[:3]
        return build(
            intent=intent,
            status="待补充信息",
            reply=prompt,
            blocks=[
                {
                    "type": "orders",
                    "orderIds": [order.id for order in order_list],
                    "note": "只能查看当前账号下的订单",
                }
            ],
            traces=[
                trace(
                    "get_my_orders",
                    f"user={customer_id} · scope=own_orders",
                    f"{len(order_list)} candidate orders: {', '.join(order.order_no for order in order_list)}",
                )
            ],
            pending_action={"intent": action_intent},
        )

    if intent == "HUMAN_HANDOFF":
        order = explicit_order or (product_matches[0] if len(product_matches) == 1 else None)
        ref_order = order or context_order
        draft = {
            "title": f"客户要求转人工 · {_short_of(ref_order) if ref_order else '售后咨询'}",
            "intent": "HUMAN_HANDOFF",
            "priority": "高",
            "orderId": ref_order.id if ref_order else None,
            "summary": {
                "need": "客户主动要求人工客服接手当前售后咨询",
                "confirmed": [
                    f"当前关联订单 {ref_order.order_no}（{_short_of(ref_order)}）" if ref_order else "客户未指定具体订单",
                    "会话状态："
                    + (
                        "资格预判待补充"
                        if session.get("pending")
                        else "预判完成，待提交申请"
                        if session.get("readyToApply")
                        else "咨询中"
                    ),
                ],
                "missing": [],
                "next": "人工客服接手会话，核对上下文与政策依据后继续处理",
            },
            "tags": ["客户要求人工", "已转人工"],
            "handoff": True,
            "handoffReason": "客户主动要求人工客服",
            "idempotencyKey": f"chat-{customer_id}-human",
        }
        blocks: list[dict] = []
        if ref_order:
            blocks.append({"type": "order", "orderId": ref_order.id})
        blocks.append(_ticket_block(draft))
        blocks.append(
            {
                "type": "handoff",
                "ticketNo": "__NEW__",
                "reason": draft["handoffReason"],
                "position": 1,
                "etaMinutes": 2,
            }
        )
        return build(
            intent="HUMAN_HANDOFF",
            status="已转人工",
            reply="好的，已为你转接人工客服，工单号 {ticketNo}。当前排队第 1 位，预计 2 分钟内接入。\n\n人工客服可以看到我们刚才的对话、已核对的订单信息和政策依据，你不需要重复描述。等待期间如果有照片或补充信息，可以直接发在这里。",
            blocks=blocks,
            traces=[
                trace(
                    "create_after_sales_ticket",
                    f"user={customer_id} · category=转人工 · priority=高",
                    "AS-__NEW__ · 待处理",
                ),
                trace("handoff_to_human", "ticket=__NEW__ · reason=客户主动要求", "已进入人工队列 · 排队第 1 位"),
            ],
            ticket_draft=draft,
            context_order_id=ref_order.id if ref_order else session.get("contextOrderId"),
        )

    if intent == "LOGISTICS_QUERY":
        target = pick_target("logistics")
        if not target.get("order"):
            return order_picker(
                target.get("candidates") or [],
                "LOGISTICS_QUERY",
                "你当前有 2 笔还没签收的订单，请告诉我想查哪一笔的物流：",
            )
        order = target["order"]
        item = _primary_item(order)

        if is_signed_not_received(trimmed, intent) and order.signed_at:
            logistics = order.logistics
            latest = logistics.events[-1] if logistics and logistics.events else None
            citations = citations_for("显示签收 没收到 签收异常 物流", item.category)
            draft = {
                "title": "物流显示已签收，但客户表示未收到",
                "intent": "LOGISTICS_QUERY",
                "priority": "高",
                "orderId": order.id,
                "summary": {
                    "need": f"{_short_of(order)}物流显示已签收，客户表示未收到包裹",
                    "confirmed": [
                        f"订单 {order.order_no}，{date_time_of(order.signed_at)} 标注签收",
                        f"最新物流：{date_time_of(latest.at)} {latest.text}" if latest else "物流状态为已签收",
                        "客户在会话中明确表示未收到",
                    ],
                    "missing": ["快递公司签收底单与派件员记录"],
                    "next": "人工联系快递公司调取签收底单，核查前不直接认定为丢件",
                },
                "tags": ["签收异常", "已转人工"],
                "handoff": True,
                "handoffReason": "物流显示已签收但客户未收到，需调取签收底单",
                "idempotencyKey": f"chat-{customer_id}-{order.id}-signed-not-received",
            }
            blocks = [{"type": "order", "orderId": order.id}]
            if logistics:
                blocks.append({"type": "logistics", "orderId": order.id})
            blocks.append(_ticket_block(draft))
            blocks.append(
                {
                    "type": "handoff",
                    "ticketNo": "__NEW__",
                    "reason": draft["handoffReason"],
                    "position": 1,
                    "etaMinutes": 2,
                }
            )
            return build(
                intent="LOGISTICS_QUERY",
                status="已转人工",
                reply=f"我查到订单 {order.order_no}（{_short_of(order)}），物流在 {date_time_of(order.signed_at)} 标注已签收。按签收异常规则，不能直接认定为丢件，需要向快递公司调取签收底单。\n\n我已创建高优先级工单 {{ticketNo}} 并转接人工客服。请先确认：收货地址是否有家人、前台或快递柜代收？人工客服会据此发起核查。",
                blocks=blocks,
                citations=citations,
                traces=[
                    trace(
                        "get_order_detail",
                        f"order_id={order.id} · session_user={customer_id}",
                        f"订单 {order.order_no}，已签收 {date_time_of(order.signed_at)}",
                    ),
                    trace(
                        "get_logistics",
                        f"order_id={order.id} · owner_check=passed",
                        f"{logistics.company} {logistics.tracking_no} · {len(logistics.events)} 条轨迹"
                        if logistics
                        else "无物流轨迹",
                    ),
                    trace(
                        "search_policy",
                        f"query=显示签收 没收到 签收异常 · category={item.category}",
                        f"{len(citations)} 个片段：{'、'.join(c['chunkId'] for c in citations) or '无命中'}",
                    ),
                    trace("create_after_sales_ticket", f"order_id={order.id} · priority=高", "AS-__NEW__ · 待处理"),
                    trace("handoff_to_human", "reason=签收未收到", "已进入人工队列 · 排队第 1 位"),
                ],
                ticket_draft=draft,
                context_order_id=order.id,
            )

        if order.status == "待发货":
            citations = citations_for("发货 什么时候 待发货 大促 多久", item.category)
            deadline = add_hours(order.paid_at, 72) if order.paid_at else None
            paid_label = date_time_of(order.paid_at) if order.paid_at else date_time_of(order.placed_at)
            return build(
                intent="LOGISTICS_QUERY",
                status="已解决",
                reply=f"订单 {order.order_no}（{_short_of(order)}）已在 {paid_label} 付款，目前状态为待发货。12 月 22 日至 31 日双旦礼遇期间，现货订单承诺 72 小时内发出{ f'，这笔订单最晚在 {date_time_of(deadline)} 前发出' if deadline else '' }；目前还没有快递揽收记录，我无法提供具体揽收时间。",
                blocks=[{"type": "order", "orderId": order.id}],
                citations=citations,
                traces=[
                    trace(
                        "get_order_detail",
                        f"order_id={order.id} · session_user={customer_id}",
                        f"订单 {order.order_no}，待发货，付款 {date_time_of(order.paid_at) if order.paid_at else '—'}",
                    ),
                    trace(
                        "search_policy",
                        f"query=发货 什么时候 待发货 大促 · category={item.category}",
                        f"{len(citations)} 个片段：{'、'.join(c['chunkId'] for c in citations) or '无命中'}",
                    ),
                ],
                context_order_id=order.id,
            )

        logistics = order.logistics
        latest = logistics.events[-1] if logistics and logistics.events else None
        if logistics is None or latest is None:
            return build(
                intent="LOGISTICS_QUERY",
                status="待补充信息",
                reply=f"订单 {order.order_no} 目前还没有物流轨迹。仓库尚未发货或物流信息尚未生成，发货后会自动生成物流单号；如果超过承诺时效仍无揽收记录，我可以为你转人工客服核对。",
                blocks=[{"type": "order", "orderId": order.id}],
                traces=[trace("get_order_detail", f"order_id={order.id} · session_user={customer_id}", "无物流轨迹")],
                context_order_id=order.id,
            )
        citations = citations_for("物流 到哪 运输 送达 时效", item.category)
        signed = logistics.status == "已签收"
        latest_location = f"（{latest.location}）" if latest.location else ""
        tail = (
            "物流显示包裹已签收；如果你实际没有收到，直接告诉我，我为你走签收异常核查。"
            if signed
            else "运输时效受线路与天气影响，我无法承诺具体送达时间；有新节点会同步更新在订单物流里。"
        )
        return build(
            intent="LOGISTICS_QUERY",
            status="已解决",
            reply=f"订单 {order.order_no}（{_short_of(order)}）目前{logistics.status}。最新物流节点：{date_time_of(latest.at)}，{latest.text}{latest_location}。\n\n{tail}",
            blocks=[{"type": "order", "orderId": order.id}, {"type": "logistics", "orderId": order.id}],
            citations=citations,
            traces=[
                trace(
                    "get_order_detail",
                    f"order_id={order.id} · session_user={customer_id}",
                    f"订单 {order.order_no}，{order.status}",
                ),
                trace(
                    "get_logistics",
                    f"order_id={order.id} · owner_check=passed",
                    f"{logistics.company} {logistics.tracking_no} · 最新：{date_time_of(latest.at)} {latest.text}",
                ),
            ],
            context_order_id=order.id,
        )

    if intent == "REFUND_PROGRESS":
        target = pick_target("refund")
        if not target.get("order"):
            candidates = target.get("candidates") or []
            if len(candidates) >= 2:
                return order_picker(candidates, "REFUND_PROGRESS", "你当前有多笔订单在售后流程中，请告诉我想查哪一笔的退款：")
            return build(
                intent="REFUND_PROGRESS",
                status="待补充信息",
                reply="当前账号下没有正在处理中的退款。如果商品想退货，可以告诉我是哪一笔订单，我先帮你判断是否符合条件。",
                blocks=[
                    {
                        "type": "orders",
                        "orderIds": [order.id for order in customer_orders[:3]],
                        "note": "选择一笔订单后可查询售后状态",
                    }
                ],
                traces=[trace("get_my_orders", f"user={customer_id} · scope=own_orders", "0 refunding orders")],
            )
        order = target["order"]
        item = _primary_item(order)
        record = order.after_sales
        if record is None:
            return build(
                intent="REFUND_PROGRESS",
                status="待补充信息",
                reply=f"订单 {order.order_no}（{_short_of(order)}）目前没有售后记录，也没有可查询的退款。如果你已经寄回商品，请告诉我退货物流单号；如果还没申请，我可以先帮你判断是否符合退货条件。",
                blocks=[{"type": "order", "orderId": order.id}],
                traces=[trace("get_order_detail", f"order_id={order.id} · session_user={customer_id}", "售后记录：无")],
                context_order_id=order.id,
            )

        citations = citations_for("退款 到账 进度 处理中 催", item.category)
        wants_remind = bool(re.search(r"催|加急|快点|还没到账|怎么还没", trimmed)) and not bool(
            re.search(r"为什么|怎么还", trimmed)
        )
        if wants_remind and record.status == "退款处理中":
            key = f"chat-{customer_id}-{order.id}-refund-remind"
            existing = find_open_ticket(key)
            if existing is not None:
                return build(
                    intent="REFUND_PROGRESS",
                    status="已创建工单",
                    reply=f"这笔订单已经有一张催办工单 {existing.ticket_no}，当前状态为「{existing.status}」，不需要重复提交。客服正在向支付渠道核实，有回执会同步给你。",
                    blocks=[_ticket_card(existing)],
                    traces=[
                        trace(
                            "get_ticket_status",
                            f"ticket_no={existing.ticket_no} · session_user={customer_id}",
                            f"{existing.status} · 幂等命中，未重复创建",
                        )
                    ],
                    citations=citations,
                    context_order_id=order.id,
                )
            record_amount = record.refund_amount if record.refund_amount is not None else order.total
            draft = {
                "title": f"退款催办 · {_short_of(order)}",
                "intent": "REFUND_PROGRESS",
                "priority": "普通",
                "orderId": order.id,
                "summary": {
                    "need": f"{_short_of(order)}退款处理中，客户要求催办确认到账",
                    "confirmed": [
                        f"订单 {order.order_no}，{record.type}申请于 {date_time_of(record.applied_at)} 提交",
                        record.note,
                        f"退款金额 {format_money(record_amount)}，状态：{record.status}",
                    ],
                    "missing": ["支付渠道回执"],
                    "next": "向支付渠道提交催办，渠道确认前不向客户承诺已到账",
                },
                "tags": ["退款催办"],
                "handoff": False,
                "handoffReason": None,
                "idempotencyKey": key,
            }
            return build(
                intent="REFUND_PROGRESS",
                status="已创建工单",
                reply=f"已为你创建退款催办工单 {{ticketNo}}，客服会向支付渠道核实进度。\n\n需要说明：当前订单状态仍为「{record.status}」，在支付渠道回执确认前，我不能告诉你退款已经到账。有结果会第一时间同步在工单里。",
                blocks=[_ticket_block(draft)],
                citations=citations,
                traces=[
                    trace(
                        "get_order_detail",
                        f"order_id={order.id} · session_user={customer_id}",
                        f"{record.type} · {record.status} · {format_money(record_amount)}",
                    ),
                    trace(
                        "create_after_sales_ticket",
                        f"order_id={order.id} · category=退款催办 · idem_key=chat-{order.id}-refund-remind",
                        "AS-__NEW__ · 待处理",
                    ),
                ],
                ticket_draft=draft,
                context_order_id=order.id,
            )

        amount_text = format_money(record.refund_amount if record.refund_amount is not None else order.total)
        blocks = [{"type": "order", "orderId": order.id}]
        choices = None
        if record.status == "退款处理中":
            blocks.append(
                {
                    "type": "choices",
                    "prompt": "需要我帮你催办吗？",
                    "options": [
                        {"id": "remind", "label": "帮我催一下", "value": "帮我催一下退款", "primary": True},
                        {"id": "human", "label": "转人工客服", "value": "转人工客服"},
                    ],
                }
            )
            choices = "after-sales"
        if record.status == "退款处理中":
            tail = "银行卡通常需要 1–3 个工作日到账；在支付渠道确认前，不能视为已到账。"
        elif record.status == "已完成":
            tail = "退款已完成，请留意原支付账户。"
        else:
            tail = "请以工单里的最新状态为准。"
        reply = (
            f"我查到订单 {order.order_no}（{_short_of(order)}）的售后记录：{record.type}申请于 {date_time_of(record.applied_at)} 提交，{record.note}。\n\n"
            f"当前状态为「{record.status}」，退款金额 {amount_text}，按原支付方式退回。{tail}"
        )
        return build(
            intent="REFUND_PROGRESS",
            status="已解决",
            reply=reply,
            blocks=blocks,
            citations=citations,
            traces=[
                trace(
                    "get_order_detail",
                    f"order_id={order.id} · session_user={customer_id}",
                    f"{record.type} · {record.status} · {amount_text}",
                ),
                trace(
                    "search_policy",
                    f"query=退款 到账 进度 处理中 · category={item.category}",
                    f"{len(citations)} 个片段：{'、'.join(c['chunkId'] for c in citations) or '无命中'}",
                ),
            ],
            choice_set=choices,
            context_order_id=order.id,
        )

    if intent == "PRODUCT_QUALITY_COMPLAINT":
        target = pick_target("quality")
        if not target.get("order"):
            return order_picker(
                target.get("candidates") or [],
                "PRODUCT_QUALITY_COMPLAINT",
                "为了核验质量问题，请先选择是哪一笔订单：",
            )
        order = target["order"]
        return _handle_eligibility(
            ctx,
            order,
            _resolve_after_sales_type(trimmed, ctx.intent_hint),
            {"reason": "quality"},
            {**base, "context_order_id": order.id},
            tracer,
        )

    if intent == "RETURN_POLICY":
        target = pick_target("return")
        if not target.get("order"):
            return order_picker(
                target.get("candidates") or [],
                "RETURN_POLICY",
                "你当前有多笔已签收订单，请选择要咨询售后的是哪一笔：",
            )
        order = target["order"]
        item = _primary_item(order)
        after_sales_type = _resolve_after_sales_type(trimmed, ctx.intent_hint)

        if order.after_sales:
            record = order.after_sales
            citations = citations_for("退款 到账 进度 处理中 退货", item.category)
            return build(
                intent="REFUND_PROGRESS",
                status="已解决",
                reply=f"订单 {order.order_no}（{_short_of(order)}）已经有一笔售后申请：{record.type}，当前状态「{record.status}」。{record.note}。\n\n如果这笔申请是你发起的，不需要重复提交；想了解退款到账时间，直接问我「退款怎么还没到账」。",
                blocks=[{"type": "order", "orderId": order.id}],
                citations=citations,
                traces=[
                    trace(
                        "get_order_detail",
                        f"order_id={order.id} · session_user={customer_id}",
                        f"已有售后：{record.type} · {record.status}",
                    ),
                    trace(
                        "search_policy",
                        f"query=退款 进度 处理中 · category={item.category}",
                        f"{len(citations)} 个片段：{'、'.join(c['chunkId'] for c in citations) or '无命中'}",
                    ),
                ],
                context_order_id=order.id,
            )

        return _handle_eligibility(
            ctx,
            order,
            after_sales_type,
            {"reason": "change-mind"},
            {**base, "context_order_id": order.id},
            tracer,
        )

    if intent == "ORDER_QUERY":
        target = pick_target("return")
        if target.get("order"):
            order = target["order"]
            citations = citations_for("订单 状态 签收 售后", _primary_item(order).category)
            items_text = "、".join(f"{item.name} ×{item.qty}" for item in order.items)
            if order.signed_at:
                tail = f"已于 {date_time_of(order.signed_at)} 签收。"
            elif order.paid_at:
                tail = f"已于 {date_time_of(order.paid_at)} 付款，等待发货。"
            else:
                tail = "尚未付款。"
            return build(
                intent="ORDER_QUERY",
                status="已解决",
                reply=f"订单 {order.order_no}：{items_text}，实付 {format_money(order.total)}，状态「{order.status}」。{tail}",
                blocks=[{"type": "order", "orderId": order.id}],
                citations=citations,
                traces=[
                    trace(
                        "get_order_detail",
                        f"order_id={order.id} · session_user={customer_id}",
                        f"订单 {order.order_no} · {order.status}",
                    )
                ],
                context_order_id=order.id,
            )
        in_transit = len([order for order in customer_orders if order.status in ("运输中", "待发货")])
        signed_count = len([order for order in customer_orders if order.signed_at])
        latest_order = customer_orders[0] if customer_orders else None
        latest_text = f"{_short_of(latest_order)}（{latest_order.status}）" if latest_order else "—"
        return build(
            intent="ORDER_QUERY",
            status="已解决",
            reply=f"你当前账号下共有 {len(customer_orders)} 笔订单：{in_transit} 笔待收货，{signed_count} 笔已签收。最近一笔是 {latest_text}。需要查物流还是申请售后？",
            blocks=[{"type": "orders", "orderIds": [order.id for order in customer_orders]}],
            traces=[
                trace(
                    "get_my_orders",
                    f"user={customer_id} · scope=own_orders",
                    f"{len(customer_orders)} orders · 仅返回本人订单",
                )
            ],
        )

    if intent == "TICKET_QUERY":
        wanted = parse_ticket_no(trimmed)
        open_tickets = [ticket for ticket in tickets if ticket.status != "已解决"]
        if wanted:
            own = next((ticket for ticket in tickets if ticket.ticket_no == wanted), None)
            if own is None:
                return build(
                    intent="TICKET_QUERY",
                    status="已解决",
                    reply=f"没有在当前账号下找到工单 {wanted}。工单只能由本人查询，请核对工单号。",
                    traces=[
                        trace(
                            "get_ticket_status",
                            f"ticket_no={wanted} · session_user={customer_id}",
                            "DENIED · NOT_FOUND_OR_NOT_OWNED",
                            "denied",
                        )
                    ],
                    audit={
                        "tool": "get_ticket_status",
                        "target": wanted,
                        "summary": "工单归属校验未通过或工单不存在，未返回任何内容",
                    },
                )
            ticket_list = [own]
        else:
            ticket_list = (open_tickets if open_tickets else tickets)[:3]
        if not ticket_list:
            return build(
                intent="TICKET_QUERY",
                status="已解决",
                reply="你目前还没有工单记录。如果遇到需要人工处理的问题，可以直接告诉我，我会为你创建工单。",
                traces=[trace("get_ticket_status", f"user={customer_id}", "0 tickets")],
            )
        summary = "；".join(f"{ticket.ticket_no}「{ticket.title}」{ticket.status}" for ticket in ticket_list)
        return build(
            intent="TICKET_QUERY",
            status="已解决",
            reply=f"你当前有 {len(ticket_list)} 张工单：{summary}。完整进度可以在「我的工单」里查看。",
            blocks=[_ticket_card(ticket) for ticket in ticket_list],
            traces=[trace("get_ticket_status", f"user={customer_id}", f"{len(ticket_list)} tickets · 仅返回本人工单")],
        )

    # ---------- OTHER ----------
    if re.search(r"你好|您好|在吗|hello|hi|嗨", trimmed, re.IGNORECASE):
        return build(
            intent="OTHER",
            status="已解决",
            reply=f"你好，{ctx.customer_name}。我是栖岸优选的售后助手澄舟，可以帮你查订单物流、解释退换货政策、预判售后资格、跟进退款，必要时转人工客服。你可以直接描述问题，或告诉我订单里的商品名称。",
        )
    return build(
        intent="OTHER",
        status="待补充信息",
        reply="我还没完全理解你的问题。可以试试这样描述：「耳机拆封了还能退吗」「我的双肩包到哪了」「退款怎么还没到账」，或者直接说「转人工客服」。",
    )


def _handle_eligibility(
    ctx: FlowContext,
    order: OrderData,
    after_sales_type: str,
    conditions: dict,
    base: dict,
    tracer: _Tracer,
) -> Outcome:
    now = ctx.now
    customer_id = ctx.customer_id
    text = ctx.text
    item = _primary_item(order)
    result = evaluate_eligibility(order, after_sales_type, conditions, ctx.rules, now)
    is_digital = any(entry.category == "数码" for entry in order.items)
    is_fragrance = any(entry.category == "香氛" for entry in order.items)

    query_parts = [item.short_name, item.category, after_sales_type, text]
    if conditions.get("activation") == "activated":
        query_parts.append("已激活 不支持 只换 质量")
    if conditions.get("activation") == "unactivated":
        query_parts.append("未激活 拆封 完好 可以申请")
    if conditions.get("reason") == "quality":
        query_parts.append("质量问题 破损 故障 凭证")
    if conditions.get("reason") == "change-mind":
        query_parts.append("无理由 超期 期限 签收")
    query = " ".join(query_parts)
    query_embedding = ctx.embed_query(query) if ctx.embed_query else None
    citations = retrieve_policy(query, item.category, ctx.chunks, 2, query_embedding=query_embedding)

    trace = tracer.trace

    condition_label = (
        (f"activation={conditions['activation']}" if conditions.get("activation") else "")
        + (f" sealedBroken={str(conditions['sealedBroken']).lower()}" if conditions.get("sealedBroken") is not None else "")
        + (f" reason={conditions['reason']}" if conditions.get("reason") else "")
    ).strip()
    eligibility_trace = trace(
        "check_after_sales_eligibility",
        f"order_id={order.id} · type={after_sales_type} · {condition_label}".strip(),
        f"{result['decision']} · {', '.join(result['reasonCodes'])}",
    )

    order_block = {"type": "order", "orderId": order.id}
    result_block = {"type": "eligibility", "orderId": order.id, "afterSalesType": after_sales_type, "result": result}
    ticket_eligibility = {**result, "orderId": order.id, "afterSalesType": after_sales_type}

    outcome_base = {
        "citations": citations,
        **base,
        "context_order_id": order.id,
        "ticket_eligibility": ticket_eligibility,
    }

    # quality path -> human review
    if result["decision"] == "NEED_HUMAN_REVIEW":
        key = f"chat-{customer_id}-{order.id}-quality"
        draft = {
            "title": f"{_short_of(order)}质量问题，申请{after_sales_type}",
            "intent": "PRODUCT_QUALITY_COMPLAINT",
            "priority": "紧急" if order.total >= 300 else "高",
            "orderId": order.id,
            "summary": {
                "need": f"{_short_of(order)}{describe_quality(text)}，客户申请{after_sales_type}",
                "confirmed": [
                    f"订单 {order.order_no}，{date_time_of(order.signed_at) + ' 签收' if order.signed_at else '尚未签收'}",
                    f"规则预判：{DECISION_LABEL[result['decision']]}（{', '.join(result['reasonCodes'])}）",
                    "客户已文字描述问题，尚未上传照片或视频",
                ],
                "missing": ["故障/破损处照片或视频", "外包装照片（如有破损）"],
                "next": "人工核验凭证，通过后按质量问题流程办理；运费由店铺承担，当前未判定责任归属",
            },
            "tags": ["质量问题", "凭证待补", "已转人工"],
            "handoff": True,
            "handoffReason": "质量问题需人工核验凭证后处理",
            "idempotencyKey": key,
        }
        resolved_existing = next(
            (ticket for ticket in ctx.tickets if ticket.idempotency_key == key and ticket.status != "已解决"),
            None,
        )
        blocks: list[dict] = [order_block, result_block]
        if resolved_existing is not None:
            blocks.append(_ticket_card(resolved_existing))
        else:
            blocks.append(_ticket_block(draft))
            blocks.append(
                {
                    "type": "handoff",
                    "ticketNo": "__NEW__",
                    "reason": draft["handoffReason"],
                    "position": 1,
                    "etaMinutes": 2,
                }
            )
        traces = [
            trace(
                "get_order_detail",
                f"order_id={order.id} · session_user={customer_id}",
                f"订单 {order.order_no} · 签收 {date_time_of(order.signed_at) if order.signed_at else '—'}",
            ),
            trace(
                "search_policy",
                f"query={item.short_name} 质量问题 · category={item.category}",
                f"{len(citations)} 个片段：{'、'.join(c['chunkId'] for c in citations) or '无命中'}",
            ),
            eligibility_trace,
        ]
        if resolved_existing is None:
            traces.append(
                trace(
                    "create_after_sales_ticket",
                    f"order_id={order.id} · priority={draft['priority']} · idem_key={key}",
                    "AS-__NEW__ · 待处理",
                )
            )
            traces.append(trace("handoff_to_human", "reason=质量问题需人工核验", "已进入人工队列 · 排队第 1 位"))
        reply = (
            f"{result['explanation']}\n\n这笔订单已经有一张处理中的质量问题工单 {resolved_existing.ticket_no}，无需重复提交。补充照片或视频可以直接发在这里，人工客服会一并核验。"
            if resolved_existing is not None
            else f"{result['explanation']}\n\n我已创建高优先级工单 {{ticketNo}} 并转接人工客服。请补充：故障或破损处的照片/视频；如有外包装破损，也请拍一下外包装。人工核验通过后会按质量问题流程为你办理{after_sales_type}，运费由店铺承担。"
        )
        payload = {
            **outcome_base,
            "intent": "PRODUCT_QUALITY_COMPLAINT",
            "status": "已转人工",
            "reply": reply,
            "blocks": blocks,
            "traces": traces,
            "ticket_draft": None if resolved_existing is not None else draft,
        }
        if resolved_existing is not None:
            payload["ticket_eligibility"] = None
        return Outcome(**payload)

    # digital: ask activation before the rule engine can decide
    if is_digital and result["decision"] == "NEED_MORE_INFO" and "ACTIVATION_UNKNOWN" in result["reasonCodes"]:
        choice_block = {
            "type": "choices",
            "prompt": "主机是否已经激活？",
            "options": [
                {"id": "unactivated", "label": "未激活", "value": "未激活", "primary": True},
                {"id": "activated", "label": "已激活", "value": "已激活"},
                {"id": "quality", "label": "有质量问题", "value": "耳机有质量问题"},
            ],
        }
        return Outcome(
            intent="RETURN_POLICY",
            status="待补充信息",
            reply=result["explanation"],
            blocks=[order_block, result_block, choice_block],
            citations=citations,
            traces=[
                trace(
                    "get_order_detail",
                    f"order_id={order.id} · session_user={customer_id}",
                    f"订单 {order.order_no}，{date_time_of(order.signed_at) + ' 签收' if order.signed_at else '未签收'}",
                ),
                trace(
                    "search_policy",
                    f"query={item.short_name} 拆封 激活 能退吗 · category={item.category}",
                    f"{len(citations)} 个片段：{'、'.join(c['chunkId'] for c in citations) or '无命中'}",
                ),
                eligibility_trace,
            ],
            next_pending={"orderId": order.id, "afterSalesType": after_sales_type, "need": "activation"},
            ready_to_apply=None,
            pending_action=None,
            context_order_id=order.id,
            ticket_draft=None,
            ticket_eligibility=ticket_eligibility,
            choice_set="activation",
            audit=None,
        )

    if is_fragrance and result["decision"] == "NEED_MORE_INFO" and "FRAGRANCE_SEAL_UNKNOWN" in result["reasonCodes"]:
        choice_block = {
            "type": "choices",
            "prompt": "礼盒塑封是否已经拆开？",
            "options": [
                {"id": "sealed", "label": "还没有拆封", "value": "还没有拆封", "primary": True},
                {"id": "opened", "label": "已经拆封", "value": "已经拆封了"},
                {"id": "quality", "label": "商品有破损", "value": "礼盒有破损"},
            ],
        }
        return Outcome(
            intent="RETURN_POLICY",
            status="待补充信息",
            reply=result["explanation"],
            blocks=[order_block, result_block, choice_block],
            citations=citations,
            traces=[
                trace(
                    "get_order_detail",
                    f"order_id={order.id} · session_user={customer_id}",
                    f"订单 {order.order_no} · 签收 {date_time_of(order.signed_at) if order.signed_at else '—'}",
                ),
                trace(
                    "search_policy",
                    f"query={item.short_name} 拆封 无理由 · category={item.category}",
                    f"{len(citations)} 个片段",
                ),
                eligibility_trace,
            ],
            next_pending={"orderId": order.id, "afterSalesType": after_sales_type, "need": "sealed"},
            ready_to_apply=None,
            pending_action=None,
            context_order_id=order.id,
            ticket_draft=None,
            ticket_eligibility=ticket_eligibility,
            choice_set="sealed",
            audit=None,
        )

    if result["decision"] == "PRELIMINARY_ELIGIBLE":
        option_block = {
            "type": "choices",
            "prompt": "需要我继续提交申请吗？",
            "options": [
                {"id": "apply", "label": f"提交{after_sales_type}申请", "value": f"提交{after_sales_type}申请", "primary": True},
                {"id": "later", "label": "我再考虑一下", "value": "先不申请"},
            ],
        }
        return Outcome(
            intent="RETURN_POLICY",
            status="已解决",
            reply=f"{result['explanation']}\n\n如果需要继续，我可以为你提交{after_sales_type}申请；预判不等于最终审核结果，退款或换货以实际审核为准。",
            blocks=[order_block, result_block, option_block],
            citations=citations,
            traces=[
                trace(
                    "get_order_detail",
                    f"order_id={order.id} · session_user={customer_id}",
                    f"订单 {order.order_no} · {date_time_of(order.signed_at) + ' 签收' if order.signed_at else '未签收'}",
                ),
                trace(
                    "search_policy",
                    f"query={item.short_name} {conditions.get('activation') or ''} 退货 · category={item.category}",
                    f"{len(citations)} 个片段：{'、'.join(c['chunkId'] for c in citations) or '无命中'}",
                ),
                eligibility_trace,
            ],
            next_pending=None,
            ready_to_apply={"orderId": order.id, "afterSalesType": after_sales_type},
            pending_action=None,
            context_order_id=order.id,
            ticket_draft=None,
            ticket_eligibility=ticket_eligibility,
            choice_set="after-sales",
            audit=None,
        )

    if result["decision"] == "PRELIMINARY_INELIGIBLE":
        is_activated_case = "DIGITAL_ACTIVATED" in result["reasonCodes"]
        options = (
            [
                {"id": "quality", "label": "有质量问题，申请核验", "value": "耳机有质量问题", "primary": True},
                {"id": "human", "label": "转人工复核", "value": "转人工客服"},
            ]
            if is_activated_case
            else [
                {"id": "human", "label": "转人工复核", "value": "转人工客服", "primary": True},
                {"id": "quality", "label": "其实有质量问题", "value": "商品有质量问题"},
            ]
        )
        return Outcome(
            intent="RETURN_POLICY",
            status="已解决",
            reply=f"{result['explanation']}\n\n以上是规则引擎的初步判断，不是最终审核结论。如果你有补充情况，可以转人工复核。",
            blocks=[order_block, result_block, {"type": "choices", "prompt": "接下来需要怎么处理？", "options": options}],
            citations=citations,
            traces=[
                trace(
                    "get_order_detail",
                    f"order_id={order.id} · session_user={customer_id}",
                    f"订单 {order.order_no} · {date_time_of(order.signed_at) + ' 签收' if order.signed_at else '未签收'}",
                ),
                trace(
                    "search_policy",
                    f"query={item.short_name} 超期 已激活 拆封 能退吗 · category={item.category}",
                    f"{len(citations)} 个片段：{'、'.join(c['chunkId'] for c in citations) or '无命中'}",
                ),
                eligibility_trace,
            ],
            next_pending=None,
            ready_to_apply=None,
            pending_action=None,
            context_order_id=order.id,
            ticket_draft=None,
            ticket_eligibility=ticket_eligibility,
            choice_set="review",
            audit=None,
        )

    # NEED_MORE_INFO for unsigned orders and other cases: explain and keep the context.
    return Outcome(
        intent="RETURN_POLICY",
        status="待补充信息",
        reply=result["explanation"],
        blocks=[order_block, result_block],
        citations=citations,
        traces=[
            trace(
                "get_order_detail",
                f"order_id={order.id} · session_user={customer_id}",
                f"订单 {order.order_no} · {order.status}",
            ),
            trace(
                "search_policy",
                f"query={item.short_name} 签收 退货 · category={item.category}",
                f"{len(citations)} 个片段",
            ),
            eligibility_trace,
        ],
        next_pending=None,
        ready_to_apply=None,
        pending_action=None,
        context_order_id=order.id,
        ticket_draft=None,
        ticket_eligibility=ticket_eligibility,
        audit=None,
    )


def _create_application_outcome(
    ctx: FlowContext, order: OrderData, after_sales_type: str, tracer: _Tracer
) -> Outcome:
    now = ctx.now
    customer_id = ctx.customer_id
    item = _primary_item(order)
    key = f"chat-{customer_id}-{order.id}-return-{after_sales_type}"
    draft = {
        "title": f"{_short_of(order)}{after_sales_type}申请",
        "intent": "RETURN_POLICY",
        "priority": "普通",
        "orderId": order.id,
        "summary": {
            "need": f"客户提交{after_sales_type}申请，等待寄回商品",
            "confirmed": [
                f"订单 {order.order_no}，{date_time_of(order.signed_at) + ' 签收' if order.signed_at else '签收时间待确认'}",
                "规则预检：初步符合售后申请条件，最终以入库质检为准",
            ],
            "missing": ["退回物流单号"],
            "next": "等待客户寄回商品；仓库签收并质检通过后进入退款流程，当前不代表退款已到账",
        },
        "tags": [f"{after_sales_type}申请", "待寄回"],
        "handoff": False,
        "handoffReason": None,
        "idempotencyKey": key,
    }
    query = f"{item.category} {item.short_name} 拆封 退货 无理由 配件 齐全"
    query_embedding = ctx.embed_query(query) if ctx.embed_query else None
    citations = retrieve_policy(query, item.category, ctx.chunks, 2, query_embedding=query_embedding)
    return Outcome(
        intent="RETURN_POLICY",
        status="已创建工单",
        reply=f"已为你提交{after_sales_type}申请，工单号 {{ticketNo}}。\n\n请在 48 小时内按工单里的退货地址寄回商品，并保持包装、配件、赠品齐全。仓库签收入库并质检通过后才会进入退款流程；现在只是申请成功，不代表退款已到账。",
        blocks=[_ticket_block(draft)],
        citations=citations,
        traces=[
            tracer.trace(
                "create_after_sales_ticket",
                f"order_id={order.id} · type={after_sales_type} · idem_key={key}",
                "AS-__NEW__ · 待处理",
            )
        ],
        next_pending=None,
        ready_to_apply=None,
        pending_action=None,
        context_order_id=order.id,
        ticket_draft=draft,
        ticket_eligibility=None,
        audit=None,
    )
