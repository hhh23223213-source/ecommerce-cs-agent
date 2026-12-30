"""Deterministic after-sales eligibility engine (policy-2026.12).

Rules are data-driven toggles; this module never calls an LLM and never mutates rules.
"""

from __future__ import annotations

from ..core.clock import hours_since
from .data import OrderData, RuleData

RULE_VERSION = "policy-2026.12"
RETURN_WINDOW_HOURS = 168
DIGITAL_FAULT_WINDOW_HOURS = 360

DECISION_LABEL = {
    "PRELIMINARY_ELIGIBLE": "初步符合",
    "PRELIMINARY_INELIGIBLE": "初步不符合",
    "NEED_MORE_INFO": "需补充信息",
    "NEED_HUMAN_REVIEW": "需人工审核",
}


def _result(
    decision: str,
    eligible: bool | None,
    reason_codes: list[str],
    explanation: str,
    rule_codes: list[str],
    now: str,
) -> dict:
    return {
        "decision": decision,
        "eligible": eligible,
        "reasonCodes": reason_codes,
        "explanation": explanation,
        "ruleVersion": RULE_VERSION,
        "ruleCodes": rule_codes,
        "checkedAt": now,
    }


def evaluate_eligibility(
    order: OrderData,
    after_sales_type: str,
    conditions: dict | None,
    rules: list[RuleData],
    now: str,
) -> dict:
    conditions = conditions or {}
    enabled = {rule.code for rule in rules if rule.enabled}
    if not order.items:
        return _result(
            "NEED_HUMAN_REVIEW", None, ["ORDER_ITEMS_MISSING"], "订单缺少商品明细，需人工核对。", [], now
        )

    primary = order.items[0]
    is_digital = any(item.category == "数码" for item in order.items)
    is_fragrance = any(item.category == "香氛" for item in order.items)
    is_quality = conditions.get("reason") == "quality"
    warranty_days = max((item.warranty_days for item in order.items), default=0)

    # 1. Unsigned parcels do not enter the return-window calculation.
    if not order.signed_at:
        if "R-UNSIGN-01" in enabled:
            return _result(
                "NEED_MORE_INFO",
                None,
                ["NOT_SIGNED"],
                "这笔订单还未发货。包裹签收后 7 天内可申请无理由退货；如果现在不需要了，可以等发货后拒收，或联系人工客服登记。"
                if order.status == "待发货"
                else "包裹尚未签收。按规则需在签收后 7 天内申请无理由退货；如果物流显示签收但实际未收到，请直接告诉我，我会为你转人工核查。",
                ["R-UNSIGN-01"],
                now,
            )

    signed_at = order.signed_at
    hours = hours_since(signed_at, now) if signed_at else 0.0
    within_return_window = signed_at is not None and hours <= RETURN_WINDOW_HOURS
    days = int(hours // 24)

    # 2. Quality issues are never decided by the agent — evidence goes to a human reviewer.
    if is_quality:
        if within_return_window and "R-QUAL-01" in enabled:
            return _result(
                "NEED_HUMAN_REVIEW",
                None,
                ["QUALITY_EVIDENCE_REQUIRED"],
                f"订单签收后 {days} 天，仍在 7 天内。质量问题需人工核验凭证（外包装与内件照片，或故障视频）；"
                f"核验通过后可办理{after_sales_type}，运费由店铺承担。当前尚未判定责任归属。",
                ["R-QUAL-01"],
                now,
            )
        if is_digital and signed_at and hours <= DIGITAL_FAULT_WINDOW_HOURS and "R-DIGI-03" in enabled:
            return _result(
                "NEED_HUMAN_REVIEW",
                None,
                ["DIGITAL_FAULT_REVIEW"],
                f"数码商品签收后 {days} 天，仍在 15 日性能故障核验期内。请提供故障视频或检测说明，"
                f"由人工核实后安排{after_sales_type}或维修；运费由店铺承担。",
                ["R-DIGI-03"],
                now,
            )
        if signed_at and hours <= warranty_days * 24:
            return _result(
                "NEED_HUMAN_REVIEW",
                None,
                ["QUALITY_EVIDENCE_REQUIRED"],
                "已超过 7 天无理由退货期限，但仍在商品保修期内。请提供故障视频或照片，由人工核验是否属于保修范围；当前不做确定承诺。",
                ["R-QUAL-01"] if "R-QUAL-01" in enabled else [],
                now,
            )
        return _result(
            "PRELIMINARY_INELIGIBLE",
            False,
            ["OUT_OF_WARRANTY"],
            "该订单已超过无理由退货期限与商品保修期，暂不符合线上售后条件；如有特殊情况可转人工复核。",
            ["R-DIGI-03"],
            now,
        )

    # 3. Change-of-mind returns are bounded by the 7-day window.
    if signed_at and hours > RETURN_WINDOW_HOURS and "R-TIME-02" in enabled:
        return _result(
            "PRELIMINARY_INELIGIBLE",
            False,
            ["OUT_OF_RETURN_WINDOW"],
            f"订单签收已 {days} 天（{round(hours)} 小时），超过 7 天无理由退货期限（168 小时）。如果商品存在质量问题，可提供照片或视频，通过质量问题通道核验。",
            ["R-TIME-02"],
            now,
        )

    # 4. Category-specific conditions.
    if is_digital and ("R-DIGI-01" in enabled or "R-DIGI-02" in enabled):
        activation = conditions.get("activation") or "unknown"
        if activation == "unknown":
            return _result(
                "NEED_MORE_INFO",
                None,
                ["ACTIVATION_UNKNOWN"],
                f"这单签收后 {days} 天，仍在 7 天内。数码商品拆封后能否无理由退货，关键看主机是否已经激活，请确认主机是否已激活。",
                [code for code in ("R-TIME-01", "R-DIGI-02", "R-DIGI-01") if code in enabled],
                now,
            )
        if activation == "activated":
            if "R-DIGI-01" in enabled:
                return _result(
                    "PRELIMINARY_INELIGIBLE",
                    False,
                    ["DIGITAL_ACTIVATED"],
                    "主机已激活，不支持 7 天无理由退货。若存在非人为性能故障，可在签收后 15 日内提供故障视频，转人工核验换货或维修。",
                    ["R-TIME-01", "R-DIGI-01"],
                    now,
                )
        elif activation == "unactivated":
            if "R-DIGI-02" in enabled:
                return _result(
                    "PRELIMINARY_ELIGIBLE",
                    True,
                    ["DIGITAL_UNACTIVATED"],
                    f"订单签收后 {days} 天，仍在 7 天内。主机未激活，外包装拆封不影响商品完好，初步符合 7 天无理由{after_sales_type}条件。请保持包装、配件与赠品齐全，最终以入库质检为准。",
                    ["R-TIME-01", "R-DIGI-02"],
                    now,
                )

    if is_fragrance and "R-FRAG-01" in enabled:
        sealed_broken = conditions.get("sealedBroken")
        if sealed_broken is None:
            return _result(
                "NEED_MORE_INFO",
                None,
                ["FRAGRANCE_SEAL_UNKNOWN"],
                f"订单签收后 {days} 天，仍在 7 天内。香氛类商品拆封后不支持无理由退货，请确认礼盒塑封是否已经拆开。",
                ["R-TIME-01", "R-FRAG-01"],
                now,
            )
        if sealed_broken:
            return _result(
                "PRELIMINARY_INELIGIBLE",
                False,
                ["FRAGRANCE_SEAL_BROKEN"],
                "香氛礼盒已拆封，影响二次销售，不支持 7 天无理由退货。若商品存在破损或漏液，可提供照片走质量问题核验。",
                ["R-TIME-01", "R-FRAG-01"],
                now,
            )
        return _result(
            "PRELIMINARY_ELIGIBLE",
            True,
            ["FRAGRANCE_UNOPENED"],
            f"订单签收后 {days} 天，礼盒塑封完好，初步符合 7 天无理由退货条件。请保持外包装与赠品齐全，最终以入库质检为准。",
            ["R-TIME-01", "R-FRAG-01"],
            now,
        )

    return _result(
        "PRELIMINARY_ELIGIBLE",
        True,
        ["WITHIN_RETURN_WINDOW"],
        f"订单签收后 {days} 天，仍在 7 天无理由退货期限内。商品需保持完好、配件与赠品齐全，初步符合{after_sales_type}条件，最终以入库质检为准。",
        ["R-TIME-01"],
        now,
    )


def decision_tone(decision: str) -> str:
    if decision == "PRELIMINARY_ELIGIBLE":
        return "pos"
    if decision == "PRELIMINARY_INELIGIBLE":
        return "neg"
    if decision in ("NEED_MORE_INFO", "NEED_HUMAN_REVIEW"):
        return "warn"
    return ""
