from __future__ import annotations

from src.triage_agent.domain.rules import (
    assign_priority,
    assign_route,
    classify_message,
    extract_signals,
    needs_human_review,
)


def _triage(message: dict):
    signals = extract_signals(message)
    category, uncertain = classify_message(signals)
    priority = assign_priority(category, signals)
    route_to = assign_route(category, signals)
    review = needs_human_review(category, signals, uncertain)
    return category, priority, route_to, review, signals


def test_active_leak_is_emergency_p1_dispatch():
    category, priority, route, review, _ = _triage(
        {"subject": "Leak", "body": "Water coming through the ceiling and still dripping.", "received_at": "2026-06-03T20:00:00+10:00"}
    )
    assert category == "EMERGENCY"
    assert priority == "P1"
    assert route == "Dispatch"
    assert review is False


def test_burning_smell_is_emergency_p1_dispatch():
    category, priority, route, _, _ = _triage(
        {"subject": "Electrical issue", "body": "There is a burning smell near a power point.", "received_at": "2026-06-03T19:00:00+10:00"}
    )
    assert category == "EMERGENCY"
    assert priority == "P1"
    assert route == "Dispatch"


def test_gutter_cleaning_out_of_scope_customer_care():
    category, _, route, _, _ = _triage(
        {"subject": "Gutter cleaning", "body": "Need pricing for gutter cleaning please.", "received_at": "2026-06-03T10:00:00+10:00"}
    )
    assert category == "OUT_OF_SCOPE"
    assert route == "Customer Care"


def test_dishwasher_repair_out_of_scope_customer_care():
    category, _, route, _, _ = _triage(
        {"subject": "Dishwasher repair", "body": "My dishwasher is broken. Can you repair it?", "received_at": "2026-06-03T10:00:00+10:00"}
    )
    assert category == "OUT_OF_SCOPE"
    assert route == "Customer Care"


def test_invoice_query_is_billing_accounts():
    category, _, route, _, _ = _triage(
        {"subject": "Invoice INV-123", "body": "I paid yesterday, can you confirm receipt?", "received_at": "2026-06-03T10:00:00+10:00"}
    )
    assert category == "BILLING"
    assert route == "Accounts"


def test_complaint_with_online_review_threat_requires_review():
    category, _, _, review, _ = _triage(
        {
            "subject": "Complaint",
            "body": "I am unhappy with your plumber and will leave an online review if this is not fixed.",
            "received_at": "2026-06-03T10:00:00+10:00",
        }
    )
    assert category == "COMPLAINT"
    assert review is True


def test_refund_over_500_requires_review():
    category, priority, route, review, _ = _triage(
        {
            "subject": "Refund request",
            "body": "Please process my refund of $720 for the cancelled job.",
            "received_at": "2026-06-03T10:00:00+10:00",
        }
    )
    assert category == "BILLING"
    assert priority == "P2"
    assert route == "Accounts"
    assert review is True


def test_complex_bathroom_renovation_quote_requires_review():
    category, priority, route, review, _ = _triage(
        {
            "subject": "Bathroom reno plumbing scope",
            "body": (
                "We are starting a full bathroom renovation and need rough-in, relocate toilet, "
                "and a written quote. Happy to send architect plans."
            ),
            "received_at": "2026-06-03T10:00:00+10:00",
        }
    )
    assert category == "QUOTE"
    assert priority == "P3"
    assert route == "Sales"
    assert review is True


def test_garbled_message_out_of_scope_and_review_true():
    category, _, _, review, _ = _triage(
        {"subject": "service request", "body": "asdf asdf test test", "received_at": "2026-06-03T10:00:00+10:00"}
    )
    assert category == "OUT_OF_SCOPE"
    assert review is True


def test_non_english_emergency_review_true():
    category, priority, route, review, _ = _triage(
        {
            "subject": "urgente",
            "body": "Hola, necesito un plomero urgente. Hay agua saliendo del calentador.",
            "received_at": "2026-06-03T10:00:00+10:00",
        }
    )
    assert category == "EMERGENCY"
    assert priority == "P1"
    assert route == "Dispatch"
    assert review is True


def test_strata_message_sets_review_or_reasoning_signal():
    category, _, route, review, signals = _triage(
        {
            "subject": "Quote for strata building",
            "body": "I am a strata manager for 8 units and need split-system servicing quotes.",
            "received_at": "2026-06-03T10:00:00+10:00",
        }
    )
    assert category == "QUOTE"
    assert route == "Sales"
    assert review is True or signals.get("is_strata")
