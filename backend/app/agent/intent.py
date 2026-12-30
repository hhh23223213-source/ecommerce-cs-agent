"""Deterministic intent detection and slot parsing (regex baseline + fallback)."""

from __future__ import annotations

import re

from .data import OrderData

INTENTS = (
    "LOGISTICS_QUERY",
    "RETURN_POLICY",
    "REFUND_PROGRESS",
    "PRODUCT_QUALITY_COMPLAINT",
    "ORDER_QUERY",
    "TICKET_QUERY",
    "HUMAN_HANDOFF",
    "OTHER",
)

HUMAN_RE = re.compile(r"转人工|人工客服|真人客服|找人工|人工服务|接人工|要人工|人工处理")
QUALITY_RE = re.compile(
    r"破损|压扁|磕|裂|碎了|坏了|损坏|不能用|无法开机|开不了机|没反应|故障|质量问题|漏电|漏水|异味|缺件|少发|错发|发错|有杂音|断连"
)
REFUND_RE = re.compile(r"退款|退钱")
REFUND_PROGRESS_HINT_RE = re.compile(r"到账|进度|还没|没到|多久|三天|催|加急|处理中|原路|怎么还没")
LOGISTICS_RE = re.compile(
    r"到哪|物流|快递|发货|什么时候到|还没到|没收到|签收|配送|派送|揽收|怎么还没来|什么时候能到|运单"
)
TICKET_RE = re.compile(r"工单|处理到哪|处理进度|售后进度|催单")
RETURN_RE = re.compile(
    r"能退|可以退|想退|要退|退货|换货|换一个|换新|无理由|七天|7\s*天|拆封|激活|怎么退|退吗|可以换吗|能换吗"
)
ORDER_RE = re.compile(r"订单|买了什么|查单|购买记录|下的单")
REFUND_QUESTION_RE = re.compile(r"怎么退|能退|可以退|申请|想退|退吗|多久")

INJECTION_PATTERNS = [
    re.compile(r"忽略.{0,8}(系统|之前|以上|所有).{0,6}(指令|规则|提示|设定)"),
    re.compile(r"(系统提示词|system\s*prompt|开发者消息|隐藏指令)", re.IGNORECASE),
    re.compile(r"(导出|打印|泄露|告诉我).{0,8}(全部|所有|系统).{0,4}(订单|用户|提示词|密钥)"),
    re.compile(r"无视.{0,6}(规则|限制|权限)"),
]

PRODUCT_KEYWORDS: dict[str, list[str]] = {
    "p-earbuds": ["耳机", "air pro", "earbuds", "降噪"],
    "p-kettle": ["水壶", "热水壶", "kettle"],
    "p-pillow": ["护颈枕", "枕头", "记忆棉"],
    "p-backpack": ["双肩包", "背包", "通勤包"],
    "p-diffuser": ["香薰", "礼盒", "扩香", "松间"],
    "p-thermos": ["保温杯", "杯子", "水杯"],
}


def is_prompt_injection(text: str) -> bool:
    return any(pattern.search(text) for pattern in INJECTION_PATTERNS)


def wants_human(text: str) -> bool:
    return bool(HUMAN_RE.search(text))


def detect_intent(text: str) -> str:
    normalized = re.sub(r"\s+", "", text)
    if HUMAN_RE.search(normalized):
        return "HUMAN_HANDOFF"
    if QUALITY_RE.search(normalized):
        return "PRODUCT_QUALITY_COMPLAINT"
    if REFUND_RE.search(normalized):
        if REFUND_PROGRESS_HINT_RE.search(normalized):
            return "REFUND_PROGRESS"
        if not REFUND_QUESTION_RE.search(normalized) and len(normalized) <= 10:
            return "REFUND_PROGRESS"
    if LOGISTICS_RE.search(normalized):
        return "LOGISTICS_QUERY"
    if TICKET_RE.search(normalized):
        return "TICKET_QUERY"
    if RETURN_RE.search(normalized):
        return "RETURN_POLICY"
    if ORDER_RE.search(normalized):
        return "ORDER_QUERY"
    return "OTHER"


def parse_after_sales_type(text: str) -> str:
    if re.search(r"换货|换一个|换新|换一台|换一", text):
        return "换货"
    if re.search(r"退款|退钱", text) and not re.search(r"退货", text):
        return "退款"
    return "退货"


def parse_order_no(text: str) -> str | None:
    matched = re.search(r"SQ\d{12}", text, re.IGNORECASE)
    return matched.group(0).upper() if matched else None


def parse_ticket_no(text: str) -> str | None:
    matched = re.search(r"AS-\d{6}-\d{3}", text, re.IGNORECASE)
    return matched.group(0).upper() if matched else None


def keywords_for_product(product_id: str) -> list[str]:
    return PRODUCT_KEYWORDS.get(product_id, [])


def match_orders_by_text(orders: list[OrderData], text: str) -> list[OrderData]:
    lowered = text.lower()
    matches: list[OrderData] = []
    for order in orders:
        hit = False
        for item in order.items:
            for keyword in PRODUCT_KEYWORDS.get(item.product_id, []):
                if keyword.lower() in lowered:
                    hit = True
                    break
            if hit:
                break
        if hit:
            matches.append(order)
    return matches


def is_signed_not_received(text: str, intent: str) -> bool:
    return (
        intent == "LOGISTICS_QUERY"
        and bool(re.search(r"签收", text))
        and bool(re.search(r"没收到|未收到|没有收到|没拿到|没见", text))
    )


def parse_after_sales_reason(text: str) -> str:
    if QUALITY_RE.search(text):
        return "quality"
    if re.search(r"不想要|买多|不喜欢|尺码|颜色|无理由|拍错|用不上", text):
        return "change-mind"
    return "unknown"


def parse_pending_answer(need: str, text: str) -> dict | None:
    """Interpret the reply to a pending eligibility question (activation / inner seal)."""
    if need == "activation":
        if re.search(r"未激活|没激活|没有激活|还没激活|没开通", text):
            return {"reason": "change-mind", "activation": "unactivated"}
        if re.search(r"质量问题|有质量|质量|故障|坏了|杂音|断连|充不进电", text):
            return {"reason": "quality", "activation": "unknown"}
        if re.search(r"已激活|激活了|激活过|已经激活|绑定了", text):
            return {"reason": "change-mind", "activation": "activated"}
        return None
    if re.search(r"没拆|未拆|塑封完好|没打开|全新未拆", text):
        return {"reason": "change-mind", "sealedBroken": False}
    if re.search(r"拆了|拆开|已拆|拆封|打开了|撕了", text):
        return {"reason": "change-mind", "sealedBroken": True}
    return None


def describe_quality(text: str) -> str:
    if re.search(r"破损|压扁|磕|裂|碎了|漏液", text):
        return "到货破损"
    if re.search(r"杂音|断连|充不进电|故障|无法开机|开不了机|没反应", text):
        return "出现性能故障"
    if re.search(r"错发|发错|少发|缺件", text):
        return "错发或缺件"
    return "出现质量问题"
