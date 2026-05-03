from __future__ import annotations

import re
from datetime import datetime
from typing import Any, Dict, Tuple

VALID_CATEGORIES = {
    "BOOKING",
    "QUOTE",
    "COMPLAINT",
    "EMERGENCY",
    "BILLING",
    "OUT_OF_SCOPE",
}
VALID_PRIORITIES = {"P1", "P2", "P3"}
VALID_ROUTES = {
    "Dispatch",
    "Sales",
    "Accounts",
    "Customer Care",
    "Customer Care + Accounts",
}

OUT_OF_SCOPE_REFERRALS = {
    "solar": "SunPath Energy",
    "pool": "AquaCorp Pools",
}

EMERGENCY_TERMS = {
    "water coming through",
    "water leak",
    "leak",
    "burst pipe",
    "sparking",
    "burning smell",
    "gas smell",
    "smell of gas",
    "smoke",
}

OUT_OF_SCOPE_TERMS = {
    "gutter",
    "roofing",
    "roof access",
    "solar panel",
    "pool plumbing",
    "pool equipment",
    "dishwasher",
    "washing machine",
    "oven repair",
    "appliance repair",
    "locksmith",
    "glazing",
    "pest control",
}

ESSENTIAL_LOSS_TERMS = {
    "no hot water",
    "hot water not working",
    "heater stopped",
    "no heating",
    "toilet not working",
}

COMPLAINT_TERMS = {
    "unhappy",
    "complaint",
    "frustrating",
    "not happy",
    "rude",
    "behaviour",
    "overcharged",
    "wrong invoice",
    "dispute",
    "disappointed",
}

BILLING_TERMS = {
    "invoice",
    "payment",
    "refund",
    "account statement",
    "paid",
    "outstanding",
    "deposit",
    "balance",
}

QUOTE_TERMS = {
    "quote",
    "estimate",
    "how much",
    "pricing",
    "price",
    "rough quote",
    "written quote",
}

BOOKING_TERMS = {
    "book",
    "booking",
    "reschedule",
    "move it",
    "available",
    "availability",
    "can someone come",
    "come tomorrow",
    "send someone",
}

NON_ENGLISH_HINTS = {
    "hola",
    "necesito",
    "pueden",
    "urgente",
    "gracias",
    "plomero",
    "hay agua",
}

SERVICE_PRICE_HINTS = {
    "ducted system installation": 9500,
    "ducted system installed": 9500,
    "switchboard upgrade": 2200,
    "bathroom renovation": 4500,
    "ev charger": 1400,
    "split-system installation": 1600,
}

KNOWN_OUTSIDE_SUBURBS = {
    "newcastle",
    "wollongong",
    "central coast",
    "blue mountains",
    "gosford",
    "canberra",
}


def _combined_text(message: Dict[str, Any]) -> str:
    parts = [
        message.get("subject") or "",
        message.get("body") or "",
    ]
    return " ".join(parts).strip()


def _to_lower(message: Dict[str, Any]) -> str:
    return _combined_text(message).lower()


def _extract_first_name(sender_name: str | None) -> str | None:
    if not sender_name:
        return None
    cleaned = re.sub(r"[^A-Za-z\s\-']", "", sender_name).strip()
    if not cleaned:
        return None
    return cleaned.split()[0]


def _parse_amounts(text: str) -> list[float]:
    matches = re.findall(r"\$\s?(\d{1,3}(?:,\d{3})*(?:\.\d+)?)", text)
    values: list[float] = []
    for raw in matches:
        try:
            values.append(float(raw.replace(",", "")))
        except ValueError:
            continue
    return values


def _parse_amount(raw: str) -> float:
    return float(raw.replace(",", ""))


def _extract_dispute_amount(text: str, amounts: list[float]) -> float:
    dispute_patterns = [
        r"(?:extra|difference|overcharge|overcharged|disputed|dispute)\D+\$\s?(\d{1,3}(?:,\d{3})*(?:\.\d+)?)",
        r"not paying\D+\$\s?(\d{1,3}(?:,\d{3})*(?:\.\d+)?)",
    ]
    for pattern in dispute_patterns:
        match = re.search(pattern, text)
        if match:
            return _parse_amount(match.group(1))

    # Fallback: if this is a billing complaint with one explicit amount, treat that as the disputed value.
    if len(amounts) == 1 and any(x in text for x in ["invoice", "billing", "charged", "charge", "refund"]):
        return float(amounts[0])
    return 0.0


def _is_garbled(text: str) -> bool:
    stripped = re.sub(r"\s+", " ", text).strip()
    if not stripped:
        return True
    tokens = re.findall(r"[a-zA-Z]+", stripped)
    lower = stripped.lower()
    if any(x in lower for x in ["asdf", "qwerty"]) and len(tokens) <= 10:
        return True
    if "test test" in lower and len(tokens) <= 10:
        return True
    if len(tokens) <= 3 and len(stripped) < 20:
        return True
    unique_ratio = len(set(t.lower() for t in tokens)) / max(1, len(tokens))
    if len(tokens) <= 8 and unique_ratio < 0.4:
        return True
    return False


def _is_non_english(text: str) -> bool:
    lower = text.lower()
    if any(term in lower for term in NON_ENGLISH_HINTS):
        return True
    ascii_ratio = sum(1 for c in text if ord(c) < 128) / max(1, len(text))
    return ascii_ratio < 0.85


def _is_after_hours(received_at: str | None) -> bool:
    if not received_at:
        return False
    stamp = received_at.replace("Z", "+00:00")
    try:
        dt = datetime.fromisoformat(stamp)
    except ValueError:
        return False
    is_weekday = dt.weekday() < 5
    return (not is_weekday) or dt.hour < 7 or dt.hour >= 18


def _contains_any(text: str, keywords: set[str]) -> bool:
    return any(word in text for word in keywords)


def _has_distress_signal(text: str, lower: str) -> bool:
    letters = [c for c in text if c.isalpha()]
    upper_ratio = (sum(1 for c in letters if c.isupper()) / len(letters)) if letters else 0.0
    if upper_ratio > 0.45 and len(letters) >= 20:
        return True
    if "!!" in text:
        return True
    if "help" in lower and any(x in lower for x in ["still going", "coming through", "dripping", "leak", "water"]):
        return True
    if any(x in lower for x in ["getting worse", "still going"]) and any(
        x in lower for x in ["dripping", "leak", "water"]
    ):
        return True
    return False


def _estimate_quote_value(text: str, amounts: list[float]) -> float:
    estimate = max(amounts) if amounts else 0.0
    quote_context = any(term in text for term in QUOTE_TERMS) or "install" in text
    if not quote_context:
        return estimate
    for phrase, value in SERVICE_PRICE_HINTS.items():
        if phrase in text:
            estimate = max(estimate, float(value))
    return estimate


def extract_signals(message: Dict[str, Any]) -> Dict[str, Any]:
    text = _combined_text(message)
    lower = text.lower()
    amounts = _parse_amounts(lower)

    service_trade = "general"
    if any(x in lower for x in ["tap", "drain", "pipe", "plumb", "toilet", "hot water"]):
        service_trade = "plumbing"
    if any(x in lower for x in ["power", "electrical", "switchboard", "burning smell", "sparking"]):
        service_trade = "electrical"
    if any(x in lower for x in ["aircon", "aircon", "ducted", "heater", "hvac", "split-system"]):
        service_trade = "hvac"

    likely_quote_value = _estimate_quote_value(lower, amounts)
    charge_amount = max(amounts) if amounts else 0.0
    dispute_amount = _extract_dispute_amount(lower, amounts)
    refund_amount = max(amounts) if "refund" in lower and amounts else 0.0
    complex_quote_scope = any(x in lower for x in ["renovation", "rough-in", "relocate toilet", "architect"]) and any(
        x in lower for x in ["quote", "written quote", "scope", "plans"]
    )

    is_no_hot_water_winter = "no hot water" in lower and any(x in lower for x in ["winter", "freezing", "june", "july", "august"])
    spanish_emergency = any(x in lower for x in ["urgente", "agua saliendo", "fuga", "calentador", "olor a gas"])
    possible_leak = any(x in lower for x in ["dripping", "drip"]) and any(
        x in lower for x in ["tap", "ceiling", "water", "pipe"]
    )
    leak_risk_language = any(x in lower for x in ["getting worse", "still going", "wasting water", "coming through"])
    is_emergency = (
        _contains_any(lower, EMERGENCY_TERMS)
        or is_no_hot_water_winter
        or spanish_emergency
        or (possible_leak and leak_risk_language)
    )

    out_of_scope_reason = None
    if _contains_any(lower, OUT_OF_SCOPE_TERMS):
        out_of_scope_reason = "catalogue_exclusion"

    referrals: list[str] = []
    if "solar" in lower:
        referrals.append(OUT_OF_SCOPE_REFERRALS["solar"])
    if "pool" in lower:
        referrals.append(OUT_OF_SCOPE_REFERRALS["pool"])

    threatened_escalation = any(
        term in lower for term in ["legal", "lawyer", "fair trading", "online review", "google review", "tribunal"]
    )

    signals = {
        "text": text,
        "lower_text": lower,
        "first_name": _extract_first_name(message.get("sender_name")),
        "is_garbled": _is_garbled(text),
        "is_non_english": _is_non_english(text),
        "is_emergency": is_emergency,
        "is_complaint": _contains_any(lower, COMPLAINT_TERMS),
        "is_billing": _contains_any(lower, BILLING_TERMS),
        "is_quote": _contains_any(lower, QUOTE_TERMS),
        "is_booking": _contains_any(lower, BOOKING_TERMS),
        "is_out_of_scope": out_of_scope_reason is not None,
        "out_of_scope_reason": out_of_scope_reason,
        "mentions_previous_complaint": any(x in lower for x in ["last week", "again", "previous complaint", "escalation"]),
        "threatened_escalation": threatened_escalation,
        "is_distressed": _has_distress_signal(text, lower),
        "service_trade": service_trade,
        "likely_quote_value": likely_quote_value,
        "charge_amount": charge_amount,
        "dispute_amount": dispute_amount,
        "refund_amount": refund_amount,
        "complex_quote_scope": complex_quote_scope,
        "essential_loss": _contains_any(lower, ESSENTIAL_LOSS_TERMS),
        "is_after_hours": _is_after_hours(message.get("received_at")),
        "is_strata": any(x in lower for x in ["strata", "multi-unit", "units", "body corporate"]),
        "outside_service_area": any(x in lower for x in KNOWN_OUTSIDE_SUBURBS) or "outside 40km" in lower,
        "referrals": referrals,
    }
    return signals


def classify_message(signals: Dict[str, Any]) -> Tuple[str, bool]:
    uncertain = False
    text = signals["lower_text"]

    if signals["is_garbled"]:
        return "OUT_OF_SCOPE", False

    if signals["is_emergency"]:
        return "EMERGENCY", False

    if signals["is_complaint"]:
        return "COMPLAINT", False

    if signals["is_out_of_scope"]:
        return "OUT_OF_SCOPE", False

    if signals["is_billing"] and not signals["is_quote"]:
        return "BILLING", False

    if signals["is_quote"]:
        return "QUOTE", False

    if signals["is_booking"]:
        return "BOOKING", False

    if "process" in text and "quote" in text:
        return "QUOTE", False

    uncertain = True
    return "QUOTE", uncertain


def assign_priority(category: str, signals: Dict[str, Any]) -> str:
    if category == "EMERGENCY":
        return "P1"

    if signals["service_trade"] == "hvac" and signals["is_after_hours"] and signals["essential_loss"]:
        return "P2"

    if category == "COMPLAINT" and signals["charge_amount"] > 1000:
        return "P2"

    if category == "BILLING" and signals["refund_amount"] > 500:
        return "P2"

    if signals["essential_loss"]:
        return "P2"

    return "P3"


def assign_route(category: str, signals: Dict[str, Any]) -> str:
    if category in {"BOOKING", "EMERGENCY"}:
        return "Dispatch"

    if category == "QUOTE":
        return "Sales"

    if category == "BILLING":
        return "Accounts"

    if category == "COMPLAINT":
        if signals["dispute_amount"] > 500:
            return "Customer Care + Accounts"
        return "Customer Care"

    return "Customer Care"


def needs_human_review(category: str, signals: Dict[str, Any], uncertain: bool) -> bool:
    if signals["is_distressed"]:
        return True
    if signals["threatened_escalation"]:
        return True
    if signals["likely_quote_value"] > 5000:
        return True
    if category == "QUOTE" and signals.get("complex_quote_scope", False):
        return True
    if signals["refund_amount"] > 500:
        return True
    if signals["is_non_english"] or signals["is_garbled"]:
        return True
    if uncertain:
        return True
    if signals["mentions_previous_complaint"]:
        return True
    if signals["is_out_of_scope"] and "pool" in signals["lower_text"]:
        return True
    if signals["is_out_of_scope"] and any(
        x in signals["lower_text"] for x in ["dishwasher", "washing machine", "oven repair", "appliance repair"]
    ):
        return True
    if signals["outside_service_area"]:
        return True
    if signals["is_strata"]:
        return True
    if category == "COMPLAINT":
        return True
    return False


def build_reasoning(
    category: str,
    priority: str,
    route_to: str,
    review: bool,
    signals: Dict[str, Any],
    uncertain: bool,
) -> str:
    reasons = [f"Classified as {category} from message intent and policy keywords."]

    if category == "EMERGENCY":
        reasons.append("Priority is P1 because the message indicates active safety or property risk.")
    elif category == "BILLING" and priority == "P2":
        reasons.append("Priority is P2 due to a high-value refund/payment issue requiring faster follow-up.")
    elif priority == "P2":
        reasons.append("Priority is P2 due to essential-function loss or after-hours HVAC constraints.")
    else:
        reasons.append("Priority is P3 as this is a standard non-urgent enquiry.")

    reasons.append(f"Routed to {route_to} per SOP routing rules.")

    review_reasons = []
    if review:
        if signals["is_distressed"]:
            review_reasons.append("customer distress language")
        if signals["threatened_escalation"]:
            review_reasons.append("threatened escalation")
        if signals["likely_quote_value"] > 5000:
            review_reasons.append("quote likely over $5,000")
        if category == "QUOTE" and signals.get("complex_quote_scope", False):
            review_reasons.append("complex renovation quote scope")
        if signals["refund_amount"] > 500:
            review_reasons.append("refund over $500")
        if signals["is_non_english"]:
            review_reasons.append("non-English content")
        if signals["is_garbled"]:
            review_reasons.append("garbled message")
        if uncertain:
            review_reasons.append("classification uncertainty")
        if signals["mentions_previous_complaint"]:
            review_reasons.append("previous escalation context")
        if signals["outside_service_area"]:
            review_reasons.append("possible out-of-area")
        if signals["is_strata"]:
            review_reasons.append("strata/body corporate ambiguity")
        if category == "COMPLAINT" and not review_reasons:
            review_reasons.append("complaint handling")

    if review_reasons:
        reasons.append("Human review flagged due to " + ", ".join(review_reasons) + ".")
    else:
        reasons.append("No escalation signals detected for human review.")

    return " ".join(reasons)
