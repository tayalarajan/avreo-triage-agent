from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Dict, List


def ensure_directories(paths: List[Path]) -> None:
    for path in paths:
        path.mkdir(parents=True, exist_ok=True)


def load_json(path: Path) -> Dict[str, Any]:
    if not path.exists():
        raise FileNotFoundError(f"Missing required file: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def save_json(path: Path, payload: Any) -> None:
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")


def _greeting(first_name: str | None) -> str:
    return f"Hi {first_name} - " if first_name else ""


def generate_fallback_reply(
    *,
    category: str,
    priority: str,
    route_to: str,
    signals: Dict[str, Any],
) -> str:
    first_name = signals.get("first_name")
    prefix = _greeting(first_name)

    if category == "BOOKING":
        wait = "within the day"
        if signals.get("is_after_hours") and priority in {"P2", "P3"}:
            wait = "first thing tomorrow"
        reply = (
            f"{prefix}got your message and we can help with that booking request. "
            f"Someone from dispatch will call {wait} to lock in the best time. "
            "- The Northwind team"
        )
        return reply

    if category == "QUOTE":
        extra = ""
        if signals.get("is_strata"):
            extra = " For strata properties, body corporate approval is your responsibility."
        reply = (
            f"{prefix}thanks for the details on the quote request. "
            f"Our Sales team will review scope and get back to you within 1 business day.{extra} "
            "- The Northwind team"
        )
        return reply

    if category == "COMPLAINT":
        reply = (
            f"{prefix}that sounds frustrating and not the experience we want you to have. "
            "Our Customer Care team will review this and call you back today to work through next steps. "
            "- The Northwind team"
        )
        return reply

    if category == "EMERGENCY":
        interim = ""
        lower = signals.get("lower_text", "")
        if "water" in lower or "leak" in lower:
            interim = " If it is safe, shut off the mains water to limit damage."
        elif "burning" in lower or "sparking" in lower:
            interim = " If it is safe, keep that circuit switched off until our team calls."
        reply = (
            f"{prefix}this sounds urgent and we are treating it as a priority. "
            f"Dispatch will call you within the hour.{interim} "
            "- The Northwind team"
        )
        return reply

    if category == "BILLING":
        reply = (
            f"{prefix}got your billing query and we will get this checked. "
            "Our Accounts team will review the invoice or payment details and respond within 1 business day. "
            "- The Northwind team"
        )
        return reply

    lower = signals.get("lower_text", "")
    referral = ""
    if "solar" in lower:
        referral = " For solar work, we recommend SunPath Energy."
    elif "pool" in lower:
        referral = " For pool-related work, we recommend AquaCorp Pools."

    reply = (
        f"{prefix}this service is outside what Northwind offers. "
        f"Our Customer Care team can point you to alternatives if needed.{referral} "
        "- The Northwind team"
    )
    return reply


def sanitize_reply(reply: str) -> str:
    cleaned = reply.replace("!", ".")
    cleaned = cleaned.replace("Dear ", "")
    cleaned = re.sub(r"\b(Kind regards|Yours sincerely)\b", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()

    if "- The Northwind team" not in cleaned:
        cleaned = f"{cleaned} - The Northwind team"

    return cleaned


def count_sentences(text: str) -> int:
    parts = [x.strip() for x in re.split(r"[.!?]+", text) if x.strip()]
    return len(parts)


def has_emoji(text: str) -> bool:
    emoji_pattern = re.compile(
        "["
        "\U0001F300-\U0001FAFF"
        "\U00002700-\U000027BF"
        "\U0001F1E0-\U0001F1FF"
        "]+",
        flags=re.UNICODE,
    )
    return bool(emoji_pattern.search(text))


def validate_reply_constraints(reply: str, *, category: str, signals: Dict[str, Any]) -> List[str]:
    errors: List[str] = []
    text = reply.strip()

    if not text and not signals.get("is_garbled"):
        errors.append("draft_reply is empty")
        return errors

    if "!" in text:
        errors.append("draft_reply contains exclamation mark")
    if has_emoji(text):
        errors.append("draft_reply contains emoji")
    if re.search(r"\bDear\b", text, re.IGNORECASE):
        errors.append("draft_reply contains forbidden greeting 'Dear'")
    if re.search(r"\bKind regards\b", text, re.IGNORECASE):
        errors.append("draft_reply contains forbidden sign-off 'Kind regards'")

    sentence_count = count_sentences(text)
    if sentence_count < 2 or sentence_count > 4:
        errors.append(f"draft_reply sentence count is {sentence_count}, expected 2-4")

    if "- The Northwind team" not in text:
        errors.append("draft_reply missing required sign-off")

    if category in {"QUOTE", "BOOKING", "OUT_OF_SCOPE"} and re.search(r"\$\d", text):
        errors.append("draft_reply includes a price quote in a non-fixed context")

    if re.search(r"\b(plumber|electrician)\s+[A-Z][a-z]+", text):
        errors.append("draft_reply names a specific tradesperson")

    return errors
