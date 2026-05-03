from __future__ import annotations

from typing import Any, Dict

from langchain_core.messages import HumanMessage, SystemMessage
from langgraph.graph import END, START, StateGraph

from ..domain.rules import (
    assign_priority,
    assign_route,
    build_reasoning,
    classify_message,
    extract_signals,
    needs_human_review,
)
from ..domain.schemas import TriageState, validate_triage_output
from ..llm.prompts import REPLY_SYSTEM_PROMPT, render_reply_user_prompt
from ..common.io_utils import generate_fallback_reply, sanitize_reply, validate_reply_constraints


def _message_text(message: Dict[str, Any]) -> str:
    subject = message.get("subject") or ""
    body = message.get("body") or ""
    if subject:
        return f"Subject: {subject}\n\n{body}".strip()
    return body.strip()


def extract_signals_node(state: TriageState) -> TriageState:
    signals = extract_signals(state["message"])
    return {"signals": signals}


def classify_message_node(state: TriageState) -> TriageState:
    category, uncertain = classify_message(state["signals"])
    return {"category": category, "signals": {**state["signals"], "uncertain": uncertain}}


def assign_priority_node(state: TriageState) -> TriageState:
    priority = assign_priority(state["category"], state["signals"])
    return {"priority": priority}


def assign_route_node(state: TriageState) -> TriageState:
    route_to = assign_route(state["category"], state["signals"])
    return {"route_to": route_to}


def check_human_review_node(state: TriageState) -> TriageState:
    review = needs_human_review(
        category=state["category"],
        signals=state["signals"],
        uncertain=bool(state["signals"].get("uncertain", False)),
    )
    reasoning = build_reasoning(
        category=state["category"],
        priority=state["priority"],
        route_to=state["route_to"],
        review=review,
        signals=state["signals"],
        uncertain=bool(state["signals"].get("uncertain", False)),
    )
    return {"needs_human_review": review, "reasoning": reasoning}


def _llm_reply(state: TriageState) -> str:
    llm = state.get("llm")
    if llm is None:
        raise RuntimeError("LLM not configured")

    user_prompt = render_reply_user_prompt(
        message=_message_text(state["message"]),
        category=state["category"],
        priority=state["priority"],
        route_to=state["route_to"],
        needs_human_review=state["needs_human_review"],
        signals=state["signals"],
    )
    result = llm.invoke([SystemMessage(content=REPLY_SYSTEM_PROMPT), HumanMessage(content=user_prompt)])
    return str(result.content).strip()


def generate_reply_node(state: TriageState) -> TriageState:
    reply = ""
    llm_enabled = bool(state.get("llm_enabled"))

    if llm_enabled:
        try:
            reply = _llm_reply(state)
        except Exception:
            reply = generate_fallback_reply(
                category=state["category"],
                priority=state["priority"],
                route_to=state["route_to"],
                signals=state["signals"],
            )
    else:
        reply = generate_fallback_reply(
            category=state["category"],
            priority=state["priority"],
            route_to=state["route_to"],
            signals=state["signals"],
        )

    return {"draft_reply": sanitize_reply(reply)}


def validate_output_node(state: TriageState) -> TriageState:
    payload = {
        "id": state["message"].get("id", ""),
        "category": state["category"],
        "priority": state["priority"],
        "route_to": state["route_to"],
        "needs_human_review": state["needs_human_review"],
        "draft_reply": state["draft_reply"],
        "reasoning": state["reasoning"],
    }

    _, schema_errors = validate_triage_output(payload)
    reply_errors = validate_reply_constraints(
        payload["draft_reply"],
        category=payload["category"],
        signals=state["signals"],
    )

    return {"validation_errors": schema_errors + reply_errors}


def build_triage_graph():
    graph = StateGraph(TriageState)
    graph.add_node("extract_signals", extract_signals_node)
    graph.add_node("classify_message", classify_message_node)
    graph.add_node("assign_priority", assign_priority_node)
    graph.add_node("assign_route", assign_route_node)
    graph.add_node("check_human_review", check_human_review_node)
    graph.add_node("generate_reply", generate_reply_node)
    graph.add_node("validate_output", validate_output_node)

    graph.add_edge(START, "extract_signals")
    graph.add_edge("extract_signals", "classify_message")
    graph.add_edge("classify_message", "assign_priority")
    graph.add_edge("assign_priority", "assign_route")
    graph.add_edge("assign_route", "check_human_review")
    graph.add_edge("check_human_review", "generate_reply")
    graph.add_edge("generate_reply", "validate_output")
    graph.add_edge("validate_output", END)

    return graph.compile()
