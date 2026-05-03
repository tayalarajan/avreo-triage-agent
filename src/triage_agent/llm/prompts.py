from __future__ import annotations

REPLY_SYSTEM_PROMPT = """You write first-response drafts for Northwind Home Services.
Follow the Tone and Style Guide strictly.
Keep replies 2 to 4 sentences.
Use plain language.
No emoji.
No exclamation marks.
No \"Dear\".
No \"Kind regards\".
No named tradesperson.
Sign off with \"- The Northwind team\".
Do not invent facts.
Do not quote non-fixed prices.
Do not promise exact times."""


def render_reply_user_prompt(
    *,
    message: str,
    category: str,
    priority: str,
    route_to: str,
    needs_human_review: bool,
    signals: dict,
) -> str:
    return f"""Customer message:
{message}

Decision:
category={category}
priority={priority}
route_to={route_to}
needs_human_review={needs_human_review}
signals={signals}

Write only the customer-facing draft reply."""
