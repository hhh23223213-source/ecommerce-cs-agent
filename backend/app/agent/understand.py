"""LLM-assisted intent understanding with deterministic regex fallback.

The LLM only classifies the message into the fixed taxonomy; it never executes tools
and any invalid / slow / failed answer falls back to `detect_intent`.
"""

from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass

from .intent import INTENTS, detect_intent, parse_after_sales_type
from .llm import LLMClient, LLMError

UNDERSTAND_SYSTEM = """你是电商售后客服 Agent 的「意图理解」模块，只负责把用户消息分类为固定意图并抽取槽位，不做回答、不调用工具。

可选 intent（必须严格使用以下枚举值）：
- LOGISTICS_QUERY：查询物流、快递到哪了、什么时候发货/送达
- RETURN_POLICY：咨询能否退货/换货/退款、拆封、激活、无理由、超期、质量问题想申请售后
- REFUND_PROGRESS：退款进度、为什么还没到账、催退款
- PRODUCT_QUALITY_COMPLAINT：商品破损、故障、有杂音、错发、少发等质量问题投诉
- ORDER_QUERY：查询订单内容、买了什么、订单状态、订单列表
- TICKET_QUERY：查询工单进度、催单、工单号
- HUMAN_HANDOFF：明确要求转人工客服
- OTHER：问候、闲聊、无法归类的问题

after_sales_type 可选值："退货" | "换货" | "退款"；无法判断时用 "退货"。
order_no：用户消息中出现的订单号（如 SQ202612240187），没有则为 null。
product_hint：用户提到的商品简称（如 耳机、水壶、双肩包、香薰、护颈枕、保温杯），没有则为 null。
confidence：0 到 1 的小数。

只输出一个 JSON 对象，不要输出解释、Markdown 代码块或多余文字。"""

_FEW_SHOTS = [
    ("耳机拆封了还能退吗？", '{"intent":"RETURN_POLICY","after_sales_type":"退货","order_no":null,"product_hint":"耳机","confidence":0.95}'),
    ("我的双肩包到哪了？", '{"intent":"LOGISTICS_QUERY","after_sales_type":"退货","order_no":null,"product_hint":"双肩包","confidence":0.96}'),
    ("退款怎么还没到账？", '{"intent":"REFUND_PROGRESS","after_sales_type":"退款","order_no":null,"product_hint":null,"confidence":0.94}'),
    ("耳机左耳有杂音，想换一个", '{"intent":"PRODUCT_QUALITY_COMPLAINT","after_sales_type":"换货","order_no":null,"product_hint":"耳机","confidence":0.93}'),
    ("你好，在吗", '{"intent":"OTHER","after_sales_type":"退货","order_no":null,"product_hint":null,"confidence":0.9}'),
]


@dataclass
class Understanding:
    intent: str
    after_sales_type: str
    source: str  # llm | rules | rules-fallback
    confidence: float
    product_hint: str | None = None
    order_no: str | None = None
    duration_ms: int = 0


def _extract_json(raw: str) -> dict | None:
    text = raw.strip()
    if text.startswith("```"):
        text = re.sub(r"^```[a-zA-Z]*\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    start = text.find("{")
    end = text.rfind("}")
    if start < 0 or end <= start:
        return None
    try:
        data = json.loads(text[start : end + 1])
    except json.JSONDecodeError:
        return None
    return data if isinstance(data, dict) else None


def rules_understanding(text: str) -> Understanding:
    return Understanding(
        intent=detect_intent(text),
        after_sales_type=parse_after_sales_type(text),
        source="rules",
        confidence=0.6,
    )


def understand_intent(text: str, llm: LLMClient) -> Understanding:
    baseline = rules_understanding(text)
    if not llm.enabled:
        return baseline

    messages: list[dict[str, str]] = [{"role": "system", "content": UNDERSTAND_SYSTEM}]
    for sample, answer in _FEW_SHOTS:
        messages.append({"role": "user", "content": sample})
        messages.append({"role": "assistant", "content": answer})
    messages.append({"role": "user", "content": text})

    started = time.perf_counter()
    try:
        raw = llm.chat(messages, max_tokens=160, temperature=0.1)
    except LLMError:
        baseline.source = "rules-fallback"
        baseline.duration_ms = round((time.perf_counter() - started) * 1000)
        return baseline

    duration_ms = round((time.perf_counter() - started) * 1000)
    data = _extract_json(raw)
    if not data:
        baseline.source = "rules-fallback"
        baseline.duration_ms = duration_ms
        return baseline

    llm_intent = str(data.get("intent", "")).strip().upper()
    llm_type = str(data.get("after_sales_type", "")).strip()
    if llm_type not in ("退货", "换货", "退款"):
        llm_type = baseline.after_sales_type
    try:
        confidence = float(data.get("confidence", 0.7))
    except (TypeError, ValueError):
        confidence = 0.7

    # Explicit human requests and the fixed taxonomy are guardrails the classifier may not override.
    if baseline.intent == "HUMAN_HANDOFF":
        intent = "HUMAN_HANDOFF"
    elif llm_intent in INTENTS and llm_intent != "OTHER":
        intent = llm_intent
    else:
        intent = baseline.intent

    product_hint = data.get("product_hint")
    order_no = data.get("order_no")
    return Understanding(
        intent=intent,
        after_sales_type=llm_type,
        source="llm" if llm_intent in INTENTS else "rules-fallback",
        confidence=max(0.0, min(1.0, confidence)),
        product_hint=product_hint if isinstance(product_hint, str) else None,
        order_no=order_no if isinstance(order_no, str) else None,
        duration_ms=duration_ms,
    )
