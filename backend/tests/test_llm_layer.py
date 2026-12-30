from __future__ import annotations

import pytest

from app.agent import compose
from app.agent.llm import LLMClient, LLMError, set_llm
from app.agent.understand import understand_intent
from app.agent.compose import ComposeInput, compose_reply, validate_reply
from conftest import FakeLLM, active_conversation, auth_header, send_chat


# --------------------------------------------------------------------------- #
# Intent understanding
# --------------------------------------------------------------------------- #
def test_understand_uses_llm_json_and_falls_back_on_garbage():
    llm = FakeLLM(['```json\n{"intent":"REFUND_PROGRESS","after_sales_type":"退款","order_no":null,"product_hint":null,"confidence":0.92}\n```'])
    result = understand_intent("钱怎么还没动静", llm)
    assert result.intent == "REFUND_PROGRESS"
    assert result.after_sales_type == "退款"
    assert result.source == "llm"
    assert result.confidence == pytest.approx(0.92)
    assert llm.calls and llm.calls[0][0]["role"] == "system"

    broken = FakeLLM(["这不是 JSON"])
    fallback = understand_intent("退款怎么还没到账", broken)
    assert fallback.source == "rules-fallback"
    assert fallback.intent == "REFUND_PROGRESS"


def test_understand_keeps_explicit_human_request_and_survives_outage():
    override = FakeLLM(['{"intent":"OTHER","after_sales_type":"退货","confidence":0.5}'])
    result = understand_intent("转人工客服", override)
    assert result.intent == "HUMAN_HANDOFF"
    assert result.source == "llm"

    outage = FakeLLM(fail=True)
    failed = understand_intent("双肩包到哪了", outage)
    assert failed.source == "rules-fallback"
    assert failed.intent == "LOGISTICS_QUERY"


def test_understand_maps_invalid_intent_to_rules():
    llm = FakeLLM(['{"intent":"SOMETHING_NEW","after_sales_type":"以旧换新","confidence":0.8}'])
    result = understand_intent("耳机拆了还能退不", llm)
    assert result.intent == "RETURN_POLICY"
    assert result.after_sales_type == "退货"
    assert result.source == "rules-fallback"


# --------------------------------------------------------------------------- #
# Grounded composition & validation
# --------------------------------------------------------------------------- #
DRAFT = (
    "已为你提交退货申请，工单号 AS-261230-001。\n\n请在 48 小时内按工单里的退货地址寄回商品。"
    "仓库质检通过后才会进入退款流程；现在只是申请成功，不代表退款已到账。"
)


def test_validate_reply_accepts_faithful_rewrite():
    good = (
        "林知夏您好，您的退货申请已提交，工单号为 AS-261230-001。麻烦您在 48 小时内按工单地址寄回商品，"
        "仓库签收并质检通过后才会进入退款流程。当前仅为申请成功，不代表退款已到账。"
    )
    assert validate_reply(good, DRAFT, "已创建工单") is None


@pytest.mark.parametrize(
    ("candidate", "reason_fragment"),
    [
        ("您的退货申请已提交，请在 48 小时内寄回商品，仓库质检通过后进入退款流程。", "工单号"),
        (DRAFT.replace("不代表退款已到账", "退款已到账，请查收"), "已到账"),
        (DRAFT.replace("不代表退款已到账。", "我们保证三天内退款到账。"), "保证"),
        ("已为你提交退货申请，工单号 AS-261230-001，请尽快寄回。", "48 小时"),
        ("简短回复", "过短"),
    ],
)
def test_validate_reply_rejects_drift_and_promises(candidate, reason_fragment):
    reason = validate_reply(candidate, DRAFT, "已创建工单")
    assert reason is not None
    assert reason_fragment in reason or "遗漏" in reason


def test_validate_reply_protects_decision_labels_and_deadlines():
    draft = "初步符合 7 天无理由退货条件，最晚在 12-31 09:41 前发出，金额 ¥239.00。"
    assert (
        validate_reply("您的订单初步符合 7 天无理由退货条件，最晚在 12-31 09:41 前发出，金额 ¥239.00。", draft, "已解决")
        is None
    )
    assert "结论" in validate_reply(
        "您的订单完全符合 7 天无理由退货条件，最晚在 12-31 09:41 前发出，金额 ¥239.00。", draft, "已解决"
    )
    assert "时间" in validate_reply("初步符合 7 天无理由退货条件，最晚在 12-31 前发出，金额 ¥239.00。", draft, "已解决")
    assert "金额" in validate_reply("初步符合 7 天无理由退货条件，最晚在 12-31 09:41 前发出。", draft, "已解决")
    assert "最晚" in validate_reply("初步符合 7 天无理由退货条件，12-31 09:41 前发出，金额 ¥239.00。", draft, "已解决")
    assert "时限" in validate_reply("初步符合无理由退货条件，最晚在 12-31 09:41 前发出，金额 ¥239.00。", draft, "已解决")


def test_compose_falls_back_on_error_or_validation_failure():
    payload = ComposeInput(
        draft=DRAFT,
        intent="RETURN_POLICY",
        status="已创建工单",
        user_text="提交退货申请",
        customer_name="林知夏",
        citations=[{"docTitle": "退换货总则", "version": "v2.3", "section": "3.1", "snippet": "7 天无理由"}],
    )

    ok_llm = FakeLLM(["知夏您好，退货申请已提交，工单号 AS-261230-001。请在 48 小时内按工单地址寄回，质检通过后才进入退款流程，当前不代表退款已到账。"])
    ok = compose_reply(payload, ok_llm)
    assert ok.used_llm is True and ok.text.startswith("知夏您好")
    user_prompt = ok_llm.calls[0][1]["content"]
    assert "参考回复" in user_prompt and "退换货总则" in user_prompt

    rogue = FakeLLM(["已为您提交，工单号 AS-261230-001，退款已到账，请查收。"])
    fallback = compose_reply(payload, rogue)
    assert fallback.used_llm is False
    assert fallback.text == DRAFT
    assert "校验未通过" in (fallback.fallback_reason or "")

    outage = FakeLLM(fail=True)
    broken = compose_reply(payload, outage)
    assert broken.used_llm is False and broken.text == DRAFT
    assert "模型调用失败" in (broken.fallback_reason or "")

    disabled = LLMClient(enabled=False)
    off = compose_reply(payload, disabled)
    assert off.used_llm is False and off.text == DRAFT and off.fallback_reason == "LLM 未启用"


# --------------------------------------------------------------------------- #
# End-to-end with a scripted LLM (no network)
# --------------------------------------------------------------------------- #
def test_chat_with_llm_records_trace_and_validates_output(client):
    # understand → compose (accepted)
    fake = FakeLLM(
        [
            '{"intent":"LOGISTICS_QUERY","after_sales_type":"退货","confidence":0.95}',
            "林知夏您好，您目前有 2 笔还没签收的订单，请告诉我想查哪一笔的物流？",
            '{"intent":"REFUND_PROGRESS","after_sales_type":"退款","confidence":0.93}',
            "已为您提交催办，退款已到账，请查收。",
        ]
    )
    set_llm(fake)
    customer = auth_header(client, "customer")
    conv_id = client.post("/api/v1/chat/sessions", headers=customer).json()["conversationId"]

    first = send_chat(client, customer, conv_id, "东西怎么还没到？")
    assistant = first["assistantMessage"]
    assert assistant["content"] == "林知夏您好，您目前有 2 笔还没签收的订单，请告诉我想查哪一笔的物流？"
    llm_trace = next(trace for trace in assistant["traces"] if trace["tool"] == "llm_generate")
    assert llm_trace["status"] == "ok"
    assert "采用模型改写" in llm_trace["output"]
    assert llm_trace["label"] == f"生成回复（{fake.model}）"
    # The deterministic blocks and session state are untouched by the model rewrite.
    assert first["session"]["pendingAction"] == {"intent": "LOGISTICS_QUERY"}
    assert any(block["type"] == "orders" for block in assistant["blocks"])
    assert len(fake.calls) == 2  # understand + compose

    second = send_chat(client, customer, conv_id, "帮我催一下退款")
    risky = second["assistantMessage"]
    assert risky["status"] == "已创建工单"
    assert "已到账" not in risky["content"]
    assert second["ticket"]["ticketNo"] in risky["content"]
    fallback_trace = next(trace for trace in risky["traces"] if trace["tool"] == "llm_generate")
    assert fallback_trace["status"] == "failed"
    assert "回退规则模板" in fallback_trace["output"]
    assert "校验未通过" in fallback_trace["output"]


def test_chat_falls_back_to_rules_when_llm_is_down(client):
    set_llm(FakeLLM(fail=True))
    customer = auth_header(client, "customer")
    conv_id = client.post("/api/v1/chat/sessions", headers=customer).json()["conversationId"]
    result = send_chat(client, customer, conv_id, "东西怎么还没到？")
    assistant = result["assistantMessage"]
    assert assistant["intent"] == "LOGISTICS_QUERY"
    assert "2 笔还没签收的订单" in assistant["content"]
    llm_trace = next(trace for trace in assistant["traces"] if trace["tool"] == "llm_generate")
    assert llm_trace["status"] == "failed"
    assert "模型调用失败" in llm_trace["output"]


def test_llm_is_not_called_for_pending_choice_answers(client):
    fake = FakeLLM(["不应该被调用"])
    set_llm(fake)
    customer = auth_header(client, "customer")
    conversation = active_conversation(client, customer)
    result = send_chat(client, customer, conversation["conversationId"], "未激活", selectedChoiceLabel="未激活")
    assert result["assistantMessage"]["intent"] == "RETURN_POLICY"
    # Understanding is skipped; compose is still allowed to polish the grounded draft.
    assert len(fake.calls) == 1
    llm_traces = [trace for trace in result["assistantMessage"].get("traces", []) if trace["tool"] == "llm_generate"]
    assert len(llm_traces) == 1 and llm_traces[0]["status"] == "failed"  # scripted rewrite is invalid
    assert "初步符合" in result["assistantMessage"]["content"]
