from __future__ import annotations

import re

from sqlalchemy import func, select

from app.models import AuditEvent, Conversation, Ticket, ToolTrace
from conftest import active_conversation, auth_header, send_chat


def _new_session(client, customer) -> dict:
    response = client.post("/api/v1/chat/sessions", headers=customer)
    assert response.status_code == 201
    return response.json()


def test_activation_flow_creates_ticket_and_escalates_same_ticket(client, db_session):
    customer = auth_header(client, "customer")
    agent = auth_header(client, "agent")
    conversation = active_conversation(client, customer)
    conv_id = conversation["conversationId"]

    # Seeded conversation is waiting for the activation answer.
    assert conversation["session"]["pending"] == {"orderId": "o-1001", "afterSalesType": "退货", "need": "activation"}

    first = send_chat(client, customer, conv_id, "未激活", selectedChoiceLabel="未激活")
    assistant = first["assistantMessage"]
    assert assistant["intent"] == "RETURN_POLICY"
    assert assistant["status"] == "已解决"
    assert first["session"]["pending"] is None
    assert first["session"]["readyToApply"] == {"orderId": "o-1001", "afterSalesType": "退货"}
    eligibility_block = next(block for block in assistant["blocks"] if block["type"] == "eligibility")
    assert eligibility_block["result"]["decision"] == "PRELIMINARY_ELIGIBLE"
    assert assistant["choiceSet"] == "after-sales"
    assert [c["chunkId"] for c in assistant["citations"]][0] == "d-2.1"
    assert first["ticket"] is None
    assert first["messages"][-3]["selectedChoice"] == "未激活"  # clicked option is recorded

    second = send_chat(client, customer, conv_id, "提交退货申请", selectedChoiceLabel="提交退货申请")
    created = second["assistantMessage"]
    ticket = second["ticket"]
    assert second["createdTicket"] is True
    assert re.fullmatch(r"AS-\d{6}-001", ticket["ticketNo"])
    assert ticket["status"] == "待处理"
    assert ticket["handoff"] is False
    assert created["status"] == "已创建工单"
    assert ticket["ticketNo"] in created["content"]
    assert "{ticketNo}" not in created["content"]
    ticket_block = next(block for block in created["blocks"] if block["type"] == "ticket")
    assert ticket_block["ticketNo"] == ticket["ticketNo"]
    assert created["traces"][0]["tool"] == "create_after_sales_ticket"
    assert "AS-AS-" not in created["traces"][0]["output"]
    # Ticket thread keeps the whole conversation, without duplicating primary keys.
    assert [m["role"] for m in ticket["messages"]][-4:] == ["customer", "assistant", "customer", "assistant"]
    assert len({m["id"] for m in ticket["messages"]}) == len(ticket["messages"])
    assert second["session"]["ticketId"] == ticket["id"]

    third = send_chat(client, customer, conv_id, "转人工客服")
    assert third["createdTicket"] is False
    assert third["ticket"]["id"] == ticket["id"]  # open ticket is escalated, not duplicated
    assert third["ticket"]["handoff"] is True
    assert third["ticket"]["priority"] == "高"
    assert third["mode"] == "handoff"
    assert db_session.scalar(select(func.count()).select_from(Ticket)) == 7  # 6 seeds + 1
    handoff_block = next(block for block in third["assistantMessage"]["blocks"] if block["type"] == "handoff")
    assert handoff_block["ticketNo"] == ticket["ticketNo"]

    ticket_id = ticket["id"]
    # Agent must take over before replying.
    denied = client.post(f"/api/v1/tickets/{ticket_id}/messages", headers=agent, json={"content": "越权回复"})
    assert denied.status_code == 403
    assert denied.json()["error"]["code"] == "forbidden"

    takeover = client.post(f"/api/v1/tickets/{ticket_id}/takeover", headers=agent)
    assert takeover.status_code == 200
    taken = takeover.json()["ticket"]
    assert taken["status"] == "处理中"
    assert taken["assignedTo"] == "周予安"
    assert "已接管会话" in taken["messages"][-1]["content"]

    replied = client.post(
        f"/api/v1/tickets/{ticket_id}/messages", headers=agent, json={"content": "你好，我是客服周予安，正在为你核对退货地址。"}
    )
    assert replied.status_code == 200
    agent_message = replied.json()["ticket"]["messages"][-1]
    assert agent_message["role"] == "agent" and agent_message["authorName"] == "周予安"

    noted = client.post(f"/api/v1/tickets/{ticket_id}/notes", headers=agent, json={"text": "已核对订单与政策。"})
    assert noted.status_code == 200
    assert noted.json()["ticket"]["notes"][-1]["text"] == "已核对订单与政策。"

    # Customer now sees the human mode, the agent reply, and never the internal notes.
    customer_view = active_conversation(client, customer)
    assert customer_view["mode"] == "human"
    assert customer_view["ticket"]["notes"] == []
    assert customer_view["messages"][-1]["role"] == "agent"
    assert customer_view["messages"][-1]["authorName"] == "周予安"

    # While a human owns the thread, customer messages wait for the human — no bot reply.
    follow_up = send_chat(client, customer, conv_id, "好的，我今晚就寄回。")
    assert follow_up["mode"] == "human"
    assert follow_up["assistantMessage"] is None
    assert follow_up["messages"][-1]["role"] == "customer"
    assert follow_up["ticket"]["messages"][-1]["role"] == "customer"

    resolved = client.post(f"/api/v1/tickets/{ticket_id}/resolve", headers=agent)
    assert resolved.status_code == 200
    assert resolved.json()["ticket"]["status"] == "已解决"
    assert resolved.json()["ticket"]["resolvedAt"] is not None

    after_resolve = active_conversation(client, customer)
    assert after_resolve["mode"] == "resolved"
    blocked = client.post(
        f"/api/v1/chat/sessions/{conv_id}/messages", headers=customer, json={"text": "还在吗？"}
    )
    assert blocked.status_code == 409
    assert blocked.json()["error"]["code"] == "conversation_resolved"

    # Tool traces and audit rows were persisted for the flow.
    traces = db_session.scalars(select(ToolTrace)).all()
    assert {"get_order_detail", "check_after_sales_eligibility", "create_after_sales_ticket", "handoff_to_human"} <= {
        trace.tool for trace in traces
    }
    assert db_session.scalar(select(func.count()).select_from(AuditEvent).where(AuditEvent.kind == "handoff")) >= 3


def test_reopen_ticket_returns_conversation_to_agent_flow(client):
    customer = auth_header(client, "customer")
    agent = auth_header(client, "agent")
    conversation = active_conversation(client, customer)
    conv_id = conversation["conversationId"]

    send_chat(client, customer, conv_id, "未激活")
    second = send_chat(client, customer, conv_id, "提交退货申请")
    ticket_id = second["ticket"]["id"]
    client.post(f"/api/v1/tickets/{ticket_id}/takeover", headers=agent)
    client.post(f"/api/v1/tickets/{ticket_id}/resolve", headers=agent)
    assert active_conversation(client, customer)["mode"] == "resolved"

    reopened = client.post(f"/api/v1/tickets/{ticket_id}/reopen", headers=agent)
    assert reopened.status_code == 200
    assert reopened.json()["ticket"]["status"] == "处理中"
    reopened_view = active_conversation(client, customer)
    assert reopened_view["mode"] == "human"
    # A reopened ticket that was never handed off stays with its owner; customer can write again.
    reply = send_chat(client, customer, conv_id, "我想补充一下寄回的单号。")
    assert reply["mode"] == "human"
    assert reply["assistantMessage"] is None


def test_new_session_starts_clean_and_deactivates_previous(client):
    customer = auth_header(client, "customer")
    old = active_conversation(client, customer)["conversationId"]
    fresh = _new_session(client, customer)
    assert fresh["conversationId"] != old
    assert fresh["mode"] == "agent"
    assert fresh["ticket"] is None
    assert len(fresh["messages"]) == 1
    assert fresh["messages"][0]["role"] == "assistant"
    assert "澄舟" in fresh["messages"][0]["content"]
    assert fresh["session"] == {
        "ticketId": None,
        "pending": None,
        "readyToApply": None,
        "pendingAction": None,
        "contextOrderId": None,
    }
    assert active_conversation(client, customer)["conversationId"] == fresh["conversationId"]
    assert client.get(f"/api/v1/chat/sessions/{old}/messages", headers=customer).status_code == 200

    admin = auth_header(client, "agent")
    other = client.get(f"/api/v1/chat/sessions/{fresh['conversationId']}/messages", headers=admin)
    assert other.status_code == 403  # staff cannot use the customer chat channel


def test_refund_reminder_is_idempotent_and_never_promises_arrival(client, db_session):
    customer = auth_header(client, "customer")
    conversation = _new_session(client, customer)
    conv_id = conversation["conversationId"]

    first = send_chat(client, customer, conv_id, "帮我催一下退款")
    assistant = first["assistantMessage"]
    assert assistant["intent"] == "REFUND_PROGRESS"
    assert assistant["status"] == "已创建工单"
    assert "退款处理中" in assistant["content"]
    assert "不能告诉你退款已经到账" in assistant["content"]
    assert "已到账" not in assistant["content"]
    ticket = first["ticket"]
    assert ticket["title"] == "退款催办 · 恒温电热水壶"
    assert ticket["priority"] == "普通"
    assert ticket["handoff"] is False

    count_before = db_session.scalar(select(func.count()).select_from(Ticket))
    second = send_chat(client, customer, conv_id, "帮我催一下退款")
    again = second["assistantMessage"]
    assert again["status"] == "已创建工单"
    assert "已经有一张催办工单" in again["content"]
    assert ticket["ticketNo"] in again["content"]
    assert second["createdTicket"] is False
    assert second["ticket"]["id"] == ticket["id"]
    assert db_session.scalar(select(func.count()).select_from(Ticket)) == count_before

    # A plain progress question explains the status and offers the reminder option.
    clean = _new_session(client, customer)
    progress = send_chat(client, customer, clean["conversationId"], "退款怎么还没到账？")
    message = progress["assistantMessage"]
    assert message["status"] == "已解决"
    assert "退款处理中" in message["content"]
    assert "1–3 个工作日" in message["content"]
    assert message["choiceSet"] == "after-sales"
    assert progress["ticket"] is None


def test_quality_complaint_creates_urgent_handoff_and_reuses_open_ticket(client, db_session):
    customer = auth_header(client, "customer")
    first_conv = _new_session(client, customer)["conversationId"]

    result = send_chat(client, customer, first_conv, "耳机有质量问题，想换货")
    assistant = result["assistantMessage"]
    ticket = result["ticket"]
    assert assistant["intent"] == "PRODUCT_QUALITY_COMPLAINT"
    assert assistant["status"] == "已转人工"
    assert ticket["priority"] == "紧急"  # order total 499 >= 300
    assert ticket["handoff"] is True
    assert ticket["intent"] == "PRODUCT_QUALITY_COMPLAINT"
    assert "故障/破损处照片或视频" in ticket["summary"]["missing"]
    assert result["mode"] == "handoff"
    eligibility = next(block for block in assistant["blocks"] if block["type"] == "eligibility")
    assert eligibility["result"]["decision"] == "NEED_HUMAN_REVIEW"
    assert "尚未判定责任归属" in eligibility["result"]["explanation"]

    count_after_first = db_session.scalar(select(func.count()).select_from(Ticket))
    # Same customer starts a new chat and complains again about the same order.
    second_conv = _new_session(client, customer)["conversationId"]
    again = send_chat(client, customer, second_conv, "耳机有质量问题，想退货")
    message = again["assistantMessage"]
    assert "已经有一张处理中的质量问题工单" in message["content"]
    assert ticket["ticketNo"] in message["content"]
    assert again["createdTicket"] is False
    assert db_session.scalar(select(func.count()).select_from(Ticket)) == count_after_first


def test_logistics_ambiguity_and_delivery_commitment(client):
    customer = auth_header(client, "customer")
    conv_id = _new_session(client, customer)["conversationId"]

    ambiguous = send_chat(client, customer, conv_id, "东西怎么还没到？")
    message = ambiguous["assistantMessage"]
    assert message["intent"] == "LOGISTICS_QUERY"
    assert ambiguous["session"]["pendingAction"] == {"intent": "LOGISTICS_QUERY"}
    orders_block = next(block for block in message["blocks"] if block["type"] == "orders")
    assert set(orders_block["orderIds"]) == {"o-1004", "o-1005"}

    chosen = send_chat(
        client,
        customer,
        conv_id,
        "查看这单：通勤双肩包（SQ202612280231）",
        forceIntent="LOGISTICS_QUERY",
        orderId="o-1004",
    )
    in_transit = chosen["assistantMessage"]
    assert "运输中" in in_transit["content"]
    assert "已发往上海徐汇网点" in in_transit["content"]
    assert "无法承诺具体送达时间" in in_transit["content"]

    picker = client.get("/api/v1/chat/sessions/active", headers=customer).json()
    assert picker["session"]["contextOrderId"] == "o-1004"

    waiting = send_chat(client, customer, picker["conversationId"], "我的香薰礼盒什么时候发货？")
    pending = waiting["assistantMessage"]
    assert "待发货" in pending["content"]
    assert "72 小时内发出" in pending["content"]
    assert "最晚在" in pending["content"]
    assert "还没有快递揽收记录" in pending["content"]


def test_signed_but_not_received_creates_handoff_ticket(client):
    agent = auth_header(client, "agent")
    # c-1005 (唐晚) has no login; use the seeded logistics flow through c-1001's own signed order.
    customer = auth_header(client, "customer")
    conv_id = _new_session(client, customer)["conversationId"]
    result = send_chat(client, customer, conv_id, "耳机显示签收了但我没收到")
    assistant = result["assistantMessage"]
    assert assistant["status"] == "已转人工"
    assert "调取签收底单" in assistant["content"]
    assert "不能直接认定为丢件" in assistant["content"]
    ticket = result["ticket"]
    assert ticket["handoff"] is True
    assert ticket["priority"] == "高"
    assert ticket["orderId"] == "o-1001"
    assert ticket["summary"]["missing"] == ["快递公司签收底单与派件员记录"]
    ticket_view = client.get(f"/api/v1/tickets/{ticket['id']}", headers=agent).json()["ticket"]
    assert any(trace["tool"] == "get_logistics" for trace in ticket_view["traces"])


def test_ticket_api_idempotency_and_validation(client, db_session):
    customer = auth_header(client, "customer")
    payload = {
        "title": "发票抬头修改",
        "intent": "OTHER",
        "priority": "普通",
        "orderId": "o-1001",
        "summary": {"need": "电子发票改公司抬头", "confirmed": ["订单 SQ202612240187"], "missing": [], "next": "财务重开"},
        "tags": ["发票"],
    }
    headers = {**customer, "Idempotency-Key": "portal-invoice-1"}
    first = client.post("/api/v1/tickets", headers=headers, json=payload)
    assert first.status_code == 201
    assert first.json()["created"] is True
    ticket_no = first.json()["ticket"]["ticketNo"]

    second = client.post("/api/v1/tickets", headers=headers, json=payload)
    assert second.status_code == 200
    assert second.json()["created"] is False
    assert second.json()["ticket"]["ticketNo"] == ticket_no
    assert db_session.scalar(select(func.count()).select_from(Ticket)) == 7

    # Idempotency key is scoped per customer / only reuses open tickets.
    agent = auth_header(client, "agent")
    resolve = client.post(f"/api/v1/tickets/{first.json()['ticket']['id']}/resolve", headers=agent)
    assert resolve.status_code == 200
    third = client.post("/api/v1/tickets", headers=headers, json=payload)
    assert third.status_code == 201
    assert third.json()["created"] is True
    assert third.json()["ticket"]["ticketNo"] != ticket_no

    foreign_order = client.post(
        "/api/v1/tickets",
        headers={**customer, "Idempotency-Key": "foreign-order"},
        json={**payload, "orderId": "o-1006"},
    )
    assert foreign_order.status_code == 404

    bad = client.post("/api/v1/tickets", headers=customer, json={**payload, "priority": "超紧急"})
    assert bad.status_code == 422
    assert bad.json()["error"]["code"] == "validation_error"


def test_knowledge_upload_index_search_disable_lifecycle(client):
    admin = auth_header(client, "admin")
    agent = auth_header(client, "agent")
    payload = {
        "title": "大促发货补充说明",
        "category": "活动",
        "version": "v1.0",
        "effectiveAt": "2026-12-30",
        "keywords": "大促,发货,时效",
        "source": "运营通知",
        "content": (
            "## 1.1 大促发货承诺\n双旦礼遇期间现货订单承诺 72 小时内发出，具体揽收时间以快递公司记录为准。\n\n"
            "## 1.2 延迟处理口径\n大促期间不承诺赔付；超过 72 小时未发出可登记人工核实。"
        ),
    }
    created = client.post("/api/v1/admin/knowledge/documents", headers=admin, json=payload)
    assert created.status_code == 201
    doc = created.json()["document"]
    assert doc["status"] == "索引中"
    assert len(doc["sections"]) == 2
    assert doc["sections"][0]["heading"] == "1.1 大促发货承诺"
    assert "大促" in doc["sections"][0]["terms"]
    doc_id = doc["id"]

    # Drafts/indexing documents never participate in retrieval before they are effective.
    before = client.get("/api/v1/admin/knowledge/search", headers=admin, params={"q": "大促 发货 时效 72 小时"}).json()
    assert all(hit["docId"] != doc_id for hit in before["hits"])

    indexed = client.post(f"/api/v1/admin/knowledge/documents/{doc_id}/index", headers=admin)
    assert indexed.status_code == 200
    body = indexed.json()
    assert body["document"]["status"] == "已生效"
    assert body["index"]["total_chunks"] == 2
    # LLM disabled in tests → keyword fallback is reported explicitly.
    assert body["index"]["embedded_chunks"] == 0
    assert "关键词检索" in body["index"]["warning"]

    after = client.get("/api/v1/admin/knowledge/search", headers=admin, params={"q": "大促 发货 时效 72 小时"}).json()
    assert after["hits"][0]["docId"] == doc_id
    assert after["hybrid"] is False

    disabled = client.patch(f"/api/v1/admin/knowledge/documents/{doc_id}", headers=admin, json={"status": "已停用"})
    assert disabled.status_code == 200
    assert disabled.json()["document"]["status"] == "已停用"
    gone = client.get("/api/v1/admin/knowledge/search", headers=admin, params={"q": "大促 发货 时效 72 小时"}).json()
    assert all(hit["docId"] != doc_id for hit in gone["hits"])

    # Agent can read but not mutate.
    assert client.get("/api/v1/admin/knowledge/documents", headers=agent).status_code == 200
    assert client.patch(f"/api/v1/admin/knowledge/documents/{doc_id}", headers=agent, json={"status": "已生效"}).status_code == 403

    too_short = client.post("/api/v1/admin/knowledge/documents", headers=admin, json={**payload, "content": "太短"})
    assert too_short.status_code == 422


def test_rule_toggle_changes_eligibility_immediately(client):
    customer = auth_header(client, "customer")
    admin = auth_header(client, "admin")
    payload = {"orderId": "o-1001", "afterSalesType": "退货", "activation": "activated", "reason": "change-mind"}

    first = client.post("/api/v1/after-sales/eligibility-check", headers=customer, json=payload).json()
    assert first["result"]["decision"] == "PRELIMINARY_INELIGIBLE"
    assert first["result"]["reasonCodes"] == ["DIGITAL_ACTIVATED"]

    toggled = client.patch("/api/v1/admin/rules/rule-digi-activated", headers=admin, json={"enabled": False})
    assert toggled.status_code == 200
    assert toggled.json()["rule"]["enabled"] is False
    assert toggled.json()["rule"]["updatedBy"] == "沈砚"

    second = client.post("/api/v1/after-sales/eligibility-check", headers=customer, json=payload).json()
    assert second["result"]["decision"] == "PRELIMINARY_ELIGIBLE"

    # Toggling back restores the original decision; audit records both changes.
    client.patch("/api/v1/admin/rules/rule-digi-activated", headers=admin, json={"enabled": True})
    third = client.post("/api/v1/after-sales/eligibility-check", headers=customer, json=payload).json()
    assert third["result"]["decision"] == "PRELIMINARY_INELIGIBLE"
    audit = client.get("/api/v1/admin/audit", headers=admin, params={"q": "R-DIGI-01"}).json()["events"]
    toggles = [event for event in audit if event["tool"] == "toggle_policy_rule"]
    assert len(toggles) == 2
    assert {event["summary"].split("规则")[0] for event in toggles} == {"停用", "启用"}

    # Eligibility check on someone else's order is a 404 for customers.
    foreign = client.post("/api/v1/after-sales/eligibility-check", headers=customer, json={"orderId": "o-1007"})
    assert foreign.status_code == 404


def test_metrics_are_reconciled_and_scoped_by_days(client):
    admin = auth_header(client, "admin")
    agent = auth_header(client, "agent")

    seven = client.get("/api/v1/admin/metrics/overview", headers=admin, params={"days": 7}).json()
    fourteen = client.get("/api/v1/admin/metrics/overview", headers=admin, params={"days": 14}).json()
    assert len(seven["trend"]) == 7 and len(fourteen["trend"]) == 14
    for overview in (seven, fourteen):
        summary = overview["summary"]
        assert sum(row["consultations"] for row in overview["trend"]) == summary["consultations"]
        assert sum(row["handoffs"] for row in overview["trend"]) == summary["handoffs"]
        assert sum(intent["consultations"] for intent in overview["intents"]) == summary["consultations"]
        assert sum(intent["handoffs"] for intent in overview["intents"]) == summary["handoffs"]
        assert sum(tool["calls"] for tool in overview["tools"]) == summary["toolCalls"]
        assert sum(tool["failures"] for tool in overview["tools"]) == summary["toolFailures"]
        assert abs(summary["autoResolveRate"] + summary["handoffRate"] - 1) < 1e-9
        assert summary["delta"] is not None
        for row in overview["trend"]:
            assert row["automatedResolved"] + row["handoffs"] == row["consultations"]
    assert seven["summary"]["consultations"] != fourteen["summary"]["consultations"]
    assert client.get("/api/v1/admin/metrics/overview", headers=agent, params={"days": 7}).status_code == 200
    assert client.get("/api/v1/admin/metrics/overview", headers=auth_header(client, "customer")).status_code == 403


def test_demo_reset_restores_seed_snapshot(client, db_session):
    customer = auth_header(client, "customer")
    conv_id = _new_session(client, customer)["conversationId"]
    send_chat(client, customer, conv_id, "帮我催一下退款")
    assert db_session.scalar(select(func.count()).select_from(Ticket)) == 7

    reset = client.post("/api/v1/admin/demo/reset", headers=customer)
    assert reset.status_code == 403
    admin = auth_header(client, "agent")
    ok = client.post("/api/v1/admin/demo/reset", headers=admin)
    assert ok.status_code == 200
    assert ok.json()["ok"] is True
    assert ok.json()["counts"]["tickets"] == 6
    assert db_session.scalar(select(func.count()).select_from(Ticket)) == 6
    assert db_session.scalar(select(func.count()).select_from(Conversation)) == 1
