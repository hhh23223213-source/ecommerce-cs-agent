"""Grounded reply composition with strict post-validation.

The deterministic flow produces facts + a template reply. The LLM is only allowed to
rephrase that reply. `validate_reply` rejects anything that adds promises, drops ticket
numbers / amounts / decision labels / deadlines, or drifts too far from the draft.
"""

from __future__ import annotations

import re
import time
from dataclasses import dataclass, field

from .llm import LLMClient, LLMError

INTENT_LABEL = {
    "LOGISTICS_QUERY": "物流查询",
    "RETURN_POLICY": "退换货政策",
    "REFUND_PROGRESS": "退款进度",
    "PRODUCT_QUALITY_COMPLAINT": "质量投诉",
    "ORDER_QUERY": "订单查询",
    "TICKET_QUERY": "工单进度",
    "HUMAN_HANDOFF": "转人工",
    "OTHER": "其他",
}

COMPOSE_SYSTEM = """你是「栖岸优选」的售后客服助手「澄舟」。你会收到一份【事实包】，请把其中「参考回复」改写成一条更自然、更有同理心的客服回复；事实与结论不能改变。

硬性规则：
1. 只能使用事实包里的信息，不得新增或推测订单、物流、金额、时效、政策、责任归属或补偿方案。
2. 不得改变规则预判结论（初步符合 / 初步不符合 / 需补充信息 / 需人工审核），不得把「初步」说成最终审核结果。
3. 不得承诺退款已到账、不得承诺具体送达时间、不得承诺审核一定通过；涉及退款时只能说明当前真实节点和参考时效。
4. 必须保留参考回复中的工单号、金额、日期时间、结论词与「最晚」等承诺口径，以及要求客户做的下一步（例如补充照片、确认激活、等待人工）。
5. 用简体中文纯文本，1–3 个自然段；语气礼貌克制，不使用「哦、呀、啦、亲」等语气词；不要 Markdown 标题、列表符号、表格、代码块或表情；不要提到「事实包」「参考回复」「草稿」。
6. 长度与参考回复接近（约 {min_len}–{max_len} 字），语气礼貌、简洁、不重复啰嗦。"""

FORBIDDEN_PHRASES = [
    "保证",
    "一定能",
    "肯定能",
    "绝对",
    "100%",
    "赔付",
]

_ARRIVAL_RE = re.compile(r"已到账|到账成功|已退款|退款成功|已退回|已收到退款")
_NEGATIONS = ("不代表", "不能", "不得", "无法", "尚未", "未", "不会", "不可", "并非", "不等于", "暂未", "没有")
_TIME_RE = re.compile(r"(\d+(?:–\d+)?)(个工作日|工作日|小时|天|日|分钟)")


def _affirmative_arrival(text: str) -> str | None:
    """Detect a promise that money has arrived / refund succeeded, ignoring negated mentions."""
    for match in _ARRIVAL_RE.finditer(text):
        window = text[max(0, match.start() - 14) : match.start()]
        if not any(negation in window for negation in _NEGATIONS):
            return match.group(0)
    return None


def _time_tokens(text: str) -> set[str]:
    normalized = re.sub(r"\s+", "", text)
    for dash in ("至", "到", "~", "-", "—"):
        normalized = normalized.replace(dash, "–")
    return {f"{match.group(1)}{match.group(2)}" for match in _TIME_RE.finditer(normalized)}

_TICKET_RE = re.compile(r"AS-\d{6}-\d{3}")
_MONEY_RE = re.compile(r"¥\d[\d,]*\.\d{2}")
_DATETIME_RE = re.compile(r"\d{2}-\d{2} \d{2}:\d{2}")
_DECISIONS = ("初步符合", "初步不符合", "需补充信息", "需人工审核")


@dataclass
class ComposeResult:
    text: str
    used_llm: bool
    fallback_reason: str | None = None
    duration_ms: int = 0
    model: str = ""


@dataclass
class ComposeInput:
    draft: str
    intent: str
    status: str
    user_text: str
    customer_name: str
    citations: list[dict] = field(default_factory=list)


def validate_reply(candidate: str, draft: str, status: str) -> str | None:
    """Return a rejection reason, or None when the candidate is safe to show."""
    text = candidate.strip()
    if not text:
        return "空回复"
    if len(text) < 16:
        return "回复过短"
    max_len = max(480, int(len(draft) * 2.4))
    if len(text) > max_len:
        return "回复过长"
    if "```" in text or re.search(r"^#{1,4}\s", text, re.MULTILINE):
        return "包含 Markdown 结构"

    for phrase in FORBIDDEN_PHRASES:
        if phrase in text and phrase not in draft:
            return f"出现未授权的承诺措辞「{phrase}」"
    arrival = _affirmative_arrival(text)
    if arrival:
        return f"出现未授权的到账/退款承诺「{arrival}」"
    missing_times = sorted(_time_tokens(draft) - _time_tokens(text))
    if missing_times:
        return f"遗漏时限 {'、'.join(missing_times)}"

    for ticket_no in set(_TICKET_RE.findall(draft)):
        if ticket_no not in text:
            return f"遗漏工单号 {ticket_no}"
    for amount in set(_MONEY_RE.findall(draft)):
        if amount not in text:
            return f"遗漏金额 {amount}"
    for moment in set(_DATETIME_RE.findall(draft)):
        if moment not in text:
            return f"遗漏时间 {moment}"
    for label in _DECISIONS:
        if label in draft and label not in text:
            return f"改变或遗漏结论「{label}」"
    if "最晚" in draft and "最晚" not in text:
        return "遗漏最晚时限口径"
    if "转人工" in draft and "人工" not in text:
        return "遗漏转人工说明"
    if "工单" in draft and "工单" not in text:
        return "遗漏工单说明"
    if "？" in draft and "？" not in text and "?" not in text:
        return "遗漏需要客户确认的问题"
    if status == "待补充信息" and draft.rstrip().endswith("？") and "？" not in text and "?" not in text:
        return "遗漏追问"
    return None


def _format_citations(citations: list[dict]) -> str:
    if not citations:
        return "（本次无政策引用）"
    lines = []
    for index, citation in enumerate(citations, start=1):
        lines.append(
            f"{index}. 《{citation.get('docTitle', '')}》{citation.get('version', '')} · "
            f"{citation.get('section', '')}：{citation.get('snippet', '')}"
        )
    return "\n".join(lines)


def compose_reply(payload: ComposeInput, llm: LLMClient) -> ComposeResult:
    draft = payload.draft
    if not llm.enabled:
        return ComposeResult(text=draft, used_llm=False, fallback_reason="LLM 未启用", model=llm.model)

    min_len = max(30, int(len(draft) * 0.6))
    max_len = int(len(draft) * 1.45) + 20
    system = COMPOSE_SYSTEM.format(min_len=min_len, max_len=max_len)
    user = (
        "【事实包】\n"
        f"- 场景：{INTENT_LABEL.get(payload.intent, payload.intent)}\n"
        f"- 会话状态：{payload.status}\n"
        f"- 客户称呼：{payload.customer_name}\n"
        f"- 客户原话：{payload.user_text}\n"
        f"- 参考回复：\n{draft}\n"
        f"- 引用的已生效政策：\n{_format_citations(payload.citations)}\n\n"
        "请输出改写后的回复正文。"
    )

    started = time.perf_counter()
    try:
        candidate = llm.chat(
            [{"role": "system", "content": system}, {"role": "user", "content": user}],
            max_tokens=max(300, min(900, len(draft) * 3)),
            temperature=0.25,
        )
    except LLMError as exc:
        return ComposeResult(
            text=draft,
            used_llm=False,
            fallback_reason=f"模型调用失败：{exc}",
            duration_ms=round((time.perf_counter() - started) * 1000),
            model=llm.model,
        )

    duration_ms = round((time.perf_counter() - started) * 1000)
    reason = validate_reply(candidate, draft, payload.status)
    if reason:
        return ComposeResult(
            text=draft,
            used_llm=False,
            fallback_reason=f"校验未通过：{reason}",
            duration_ms=duration_ms,
            model=llm.model,
        )
    return ComposeResult(text=candidate, used_llm=True, duration_ms=duration_ms, model=llm.model)
