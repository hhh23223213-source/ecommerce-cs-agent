from __future__ import annotations

from app.agent.policy import evaluate_eligibility
from app.services import orders as orders_service
from app.services import rules as rules_service

NOW = "2026-12-29T21:00:00+08:00"


def _order(db, order_id: str):
    return next(item for item in orders_service.load_order_data(db) if item.id == order_id)


def _rules(db):
    return rules_service.load_rule_data(db)


def test_digital_unactivated_is_preliminarily_eligible(db_session):
    order = _order(db_session, "o-1001")  # signed 2026-12-26 14:32, 3 days before NOW
    result = evaluate_eligibility(order, "退货", {"activation": "unactivated", "reason": "change-mind"}, _rules(db_session), NOW)
    assert result["decision"] == "PRELIMINARY_ELIGIBLE"
    assert result["eligible"] is True
    assert result["reasonCodes"] == ["DIGITAL_UNACTIVATED"]
    assert result["ruleCodes"] == ["R-TIME-01", "R-DIGI-02"]
    assert "3 天" in result["explanation"]
    assert "最终以入库质检为准" in result["explanation"]


def test_digital_activated_is_ineligible_unless_rule_disabled(db_session):
    order = _order(db_session, "o-1001")
    rules = _rules(db_session)
    blocked = evaluate_eligibility(order, "退货", {"activation": "activated", "reason": "change-mind"}, rules, NOW)
    assert blocked["decision"] == "PRELIMINARY_INELIGIBLE"
    assert blocked["reasonCodes"] == ["DIGITAL_ACTIVATED"]

    for rule in rules:
        if rule.code == "R-DIGI-01":
            rule.enabled = False
    softened = evaluate_eligibility(order, "退货", {"activation": "activated", "reason": "change-mind"}, rules, NOW)
    assert softened["decision"] == "PRELIMINARY_ELIGIBLE"
    assert softened["reasonCodes"] == ["WITHIN_RETURN_WINDOW"]


def test_activation_unknown_asks_for_more_info(db_session):
    order = _order(db_session, "o-1001")
    result = evaluate_eligibility(order, "退货", {"reason": "change-mind"}, _rules(db_session), NOW)
    assert result["decision"] == "NEED_MORE_INFO"
    assert result["reasonCodes"] == ["ACTIVATION_UNKNOWN"]
    assert "激活" in result["explanation"]


def test_return_window_expires_after_168_hours(db_session):
    order = _order(db_session, "o-1008")  # signed 2026-12-17 09:18 → 12 days
    result = evaluate_eligibility(order, "退货", {"reason": "change-mind"}, _rules(db_session), NOW)
    assert result["decision"] == "PRELIMINARY_INELIGIBLE"
    assert result["reasonCodes"] == ["OUT_OF_RETURN_WINDOW"]
    assert "12 天" in result["explanation"]
    assert "168 小时" in result["explanation"]


def test_expired_rule_can_be_toggled_off(db_session):
    order = _order(db_session, "o-1008")
    rules = _rules(db_session)
    for rule in rules:
        if rule.code == "R-TIME-02":
            rule.enabled = False
    result = evaluate_eligibility(order, "退货", {"reason": "change-mind"}, rules, NOW)
    assert result["decision"] == "PRELIMINARY_ELIGIBLE"


def test_fragrance_seal_rules(db_session):
    order = _order(db_session, "o-1005")
    # o-1005 is 待发货 (unsigned) → unsigned rule fires first.
    unsigned = evaluate_eligibility(order, "退货", {"reason": "change-mind"}, _rules(db_session), NOW)
    assert unsigned["decision"] == "NEED_MORE_INFO"
    assert unsigned["reasonCodes"] == ["NOT_SIGNED"]

    # Simulate a signed fragrance parcel.
    order.signed_at = "2026-12-27T10:00:00+08:00"
    unknown = evaluate_eligibility(order, "退货", {"reason": "change-mind"}, _rules(db_session), NOW)
    assert unknown["reasonCodes"] == ["FRAGRANCE_SEAL_UNKNOWN"]
    broken = evaluate_eligibility(order, "退货", {"reason": "change-mind", "sealedBroken": True}, _rules(db_session), NOW)
    assert broken["decision"] == "PRELIMINARY_INELIGIBLE"
    assert broken["reasonCodes"] == ["FRAGRANCE_SEAL_BROKEN"]
    intact = evaluate_eligibility(order, "退货", {"reason": "change-mind", "sealedBroken": False}, _rules(db_session), NOW)
    assert intact["decision"] == "PRELIMINARY_ELIGIBLE"


def test_quality_issues_always_go_to_human_review(db_session):
    order = _order(db_session, "o-1001")
    result = evaluate_eligibility(order, "退货", {"reason": "quality"}, _rules(db_session), NOW)
    assert result["decision"] == "NEED_HUMAN_REVIEW"
    assert result["eligible"] is None
    assert result["reasonCodes"] == ["QUALITY_EVIDENCE_REQUIRED"]
    assert "尚未判定责任归属" in result["explanation"]

    # After 7 days but within the 15-day digital fault window → still human review.
    result_fault = evaluate_eligibility(
        order, "换货", {"reason": "quality"}, _rules(db_session), "2027-01-04T10:00:00+08:00"
    )
    assert result_fault["decision"] == "NEED_HUMAN_REVIEW"
    assert result_fault["reasonCodes"] == ["DIGITAL_FAULT_REVIEW"]


def test_non_digital_within_window_is_eligible(db_session):
    order = _order(db_session, "o-1002")  # kettle, signed 12-23 16:08 → 6 days
    result = evaluate_eligibility(order, "退货", {"reason": "change-mind"}, _rules(db_session), NOW)
    assert result["decision"] == "PRELIMINARY_ELIGIBLE"
    assert result["reasonCodes"] == ["WITHIN_RETURN_WINDOW"]
    assert result["ruleCodes"] == ["R-TIME-01"]
