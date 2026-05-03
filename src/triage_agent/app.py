from __future__ import annotations

import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

from dotenv import load_dotenv

from .common.io_utils import ensure_directories, load_json, save_json
from .evaluation.benchmark import compare_with_benchmark
from .workflow.graph import build_triage_graph


def _project_root() -> Path:
    return Path(__file__).resolve().parent.parent.parent


def _load_messages(path: Path) -> List[Dict[str, Any]]:
    payload = load_json(path)
    if "messages" not in payload or not isinstance(payload["messages"], list):
        raise ValueError(f"Invalid messages format in {path}")
    return payload["messages"]


def _load_benchmark(path: Path) -> List[Dict[str, Any]]:
    payload = load_json(path)
    if "decisions" not in payload or not isinstance(payload["decisions"], list):
        raise ValueError(f"Invalid benchmark format in {path}")
    return payload["decisions"]


def _init_llm() -> tuple[bool, Any]:
    api_key = os.getenv("OPENAI_API_KEY", "").strip()
    if not api_key or api_key == "your_openai_api_key_here":
        return False, None

    try:
        from langchain_openai import ChatOpenAI

        llm = ChatOpenAI(
            model=os.getenv("OPENAI_MODEL", "gpt-4o-mini"),
            temperature=0,
        )
        return True, llm
    except Exception:
        return False, None


def _build_assessment_notes(metrics: Dict[str, float], llm_mode: bool) -> str:
    return f"""# Assessment Notes

## 1. Approach
- LangGraph orchestrates a single, explicit triage workflow from signal extraction through validation.
- Rule-based nodes handle all operational decisions (category, priority, route, human review) for deterministic and auditable behaviour.
- ChatOpenAI is used only for tone-compliant first-response drafting when an API key is available.
- Fallback template replies are used when the API key is missing, so reproducibility does not depend on external credentials.
- Outputs are validated before saving using Pydantic and reply policy checks.

## 2. Rules implemented
- Classification rules: exactly one category; COMPLAINT overrides mixed complaint/request messages; QUOTE is default over BOOKING when ambiguous; listed out-of-scope services mapped to OUT_OF_SCOPE.
- Priority rules: EMERGENCY always P1; after-hours HVAC essential-loss requests are P2; complaint over $1,000 is P2; otherwise P3.
- Routing rules: BOOKING/EMERGENCY -> Dispatch, QUOTE -> Sales, BILLING -> Accounts, COMPLAINT -> Customer Care, OUT_OF_SCOPE -> Customer Care; billing disputes over $500 use Customer Care + Accounts.
- Human review rules: threats/escalation, quote > $5,000, refund > $500, non-English/garbled text, classification uncertainty, prior escalations, borderline catalogue scope, outside service area, strata ambiguity.
- Catalogue/out-of-scope rules: explicit exclusions include gutter cleaning, roofing/full roof access, solar, pool plumbing/equipment, appliance repair, locksmithing, glazing, pest control.
- Service-area/strata rules: outside 40km is escalated for review; strata jobs include body corporate responsibility messaging.
- Tone guide rules: 2-4 sentences, plain language, specific acknowledgement, no emoji/exclamation/formal greeting/sign-off, no named tradie, and Northwind team sign-off.

## 3. Benchmark disagreements and judgement calls
MSG-004:
Benchmark routes to Customer Care + Accounts, but the disputed amount is $150. The SOP says Accounts is cc'd only when a complaint involves a billing dispute over $500. Strictly, Customer Care only is more supported. Human review is correct because the customer threatens an online review.

MSG-008:
Benchmark sets needs_human_review = true for bathroom renovation plumbing. The catalogue lists bathroom renovation plumbing from $4,500, below the explicit $5,000 review threshold. Human review is safe, but false is defensible by strict rule.

MSG-010:
Benchmark correctly treats this as a judgement call because it is a strata/multi-unit job, but the draft requirements miss an important catalogue instruction: customers on strata property should be told body corporate approval is their responsibility.

MSG-017:
Benchmark sets P2 for a conduct complaint with a $280 invoice. COMPLAINT and human review are correct, but P3 is defensible by strict SOP because there is no safety issue, no essential function loss, and no complaint involving a charge over $1,000.

MSG-020:
Benchmark says human review false. However, the exposed brick wall may complicate installation, so human review true is defensible under the SOP's "when in doubt, flag" approach, although false is also reasonable.

MSG-001:
Classification as BOOKING/P3 is correct. However, the benchmark says not to include a price, while tap washer replacement is a fixed $120 catalogue service. The price rule is debatable. I would still avoid quoting because the customer did not ask for price and the exact fault may need assessment.

MSG-002:
The benchmark keeps needs_human_review = false. A stricter escalation posture could set this to true because the all-caps style and urgency suggest distress. Benchmark false is still defensible because EMERGENCY/P1 already forces immediate dispatch handling.

Additional candidate note on MSG-001:
Some reviewers may argue this sits between non-urgent booking and water-risk wording. I treated it as BOOKING/P3 because the customer explicitly says it is not dramatic and describes a week-long drip rather than an active leak event.

## 4. Contradictions found across SOP/catalogue/tone guide
The clearest contradiction is refund ownership. The SOP classifies refund enquiries as BILLING and routes BILLING to Accounts. It also says Accounts handles invoices, payments, and refunds. However, the Service Catalogue says refunds for completed work are handled case-by-case through Customer Care. This creates an operational conflict. In production, I would resolve it by routing ordinary refund/payment-status questions to Accounts, but completed-work refund disputes to Customer Care, with Accounts included where payment verification is needed.

The SOP has an ambiguity around no hot water/heating. It lists "no hot water in winter" as an emergency example, but the priority table also says loss of hot water without immediate damage is P2. This needs clarification.

## 5. Reproducibility
- The project can run with or without an OpenAI API key.
- LLM mode improves reply quality.
- Fallback mode ensures reviewers can reproduce outputs without external credentials.
- Run mode used in this execution: {"LLM mode" if llm_mode else "Fallback mode"}.

## 6. Limitations and next steps
- Rules are transparent but keyword-based edge cases could be improved.
- Future version could use retrieval over SOP/catalogue/tone guide.
- Add regression tests for each benchmark case.
- Add stronger suburb/service-radius validation.
- Add formal language detection for non-English messages.
- Add tracing or structured logs for production monitoring.

## Accuracy snapshot
- Strict accuracy: {metrics['strict_accuracy']:.2%}
- Category accuracy: {metrics['category_accuracy']:.2%}
- Priority accuracy: {metrics['priority_accuracy']:.2%}
- Route accuracy: {metrics['route_accuracy']:.2%}
- Human review accuracy: {metrics['review_accuracy']:.2%}
"""


def run() -> int:
    load_dotenv()

    root = _project_root()
    data_dir = root / "data"
    output_dir = root / "output"
    writeup_dir = root / "writeup"
    ensure_directories([output_dir, writeup_dir])

    messages_path = data_dir / "05_Inbound_Messages.json"
    benchmark_path = data_dir / "06_Benchmark.json"

    try:
        messages = _load_messages(messages_path)
        benchmark = _load_benchmark(benchmark_path)
    except (FileNotFoundError, ValueError) as exc:
        print(f"Error: {exc}")
        return 1

    llm_enabled, llm = _init_llm()
    if llm_enabled:
        print("OPENAI_API_KEY detected. Running in LLM mode for reply drafting.")
    else:
        print("OPENAI_API_KEY missing or unavailable. Running in fallback template mode.")

    graph = build_triage_graph()
    results: List[Dict[str, Any]] = []

    for message in messages:
        state = graph.invoke(
            {
                "message": message,
                "llm_enabled": llm_enabled,
                "llm": llm,
                "validation_errors": [],
            }
        )

        result = {
            "id": message.get("id", ""),
            "category": state.get("category"),
            "priority": state.get("priority"),
            "route_to": state.get("route_to"),
            "needs_human_review": state.get("needs_human_review"),
            "draft_reply": state.get("draft_reply", ""),
            "reasoning": state.get("reasoning", ""),
        }
        results.append(result)

    run_mode = "llm" if llm_enabled else "fallback"
    triage_payload = {
        "_meta": {
            "description": "Agent triage decisions for inbound messages in benchmark-compatible structure.",
            "generated_at_utc": datetime.now(timezone.utc).isoformat(),
            "mode": run_mode,
            "fields": {
                "category": "BOOKING | QUOTE | COMPLAINT | EMERGENCY | BILLING | OUT_OF_SCOPE",
                "priority": "P1 | P2 | P3",
                "route_to": "Dispatch | Sales | Accounts | Customer Care | Customer Care + Accounts",
                "needs_human_review": "true | false",
            },
        },
        "decisions": results,
    }
    save_json(output_dir / "triage_results.json", triage_payload)

    benchmark_df, metrics = compare_with_benchmark(results, benchmark)
    benchmark_df.to_csv(output_dir / "benchmark_comparison.csv", index=False)

    summary_payload = {
        "_meta": {
            "description": "Per-record strict match and per-field match summary against benchmark.",
            "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        },
        "overall": metrics,
        "per_record": benchmark_df[
            ["id", "matched_fields_count", "total_fields", "strict_record_match", "mismatched_fields"]
        ].to_dict(orient="records"),
        "per_field_accuracy": {
            "category": metrics["category_accuracy"],
            "priority": metrics["priority_accuracy"],
            "route_to": metrics["route_accuracy"],
            "needs_human_review": metrics["review_accuracy"],
        },
    }
    save_json(output_dir / "benchmark_summary.json", summary_payload)

    assessment_notes = _build_assessment_notes(metrics, llm_enabled)
    (writeup_dir / "assessment_notes.md").write_text(assessment_notes, encoding="utf-8")

    print(f"Processed {len(results)} messages")
    print(f"Strict record matches: {metrics['strict_record_matches']}/{metrics['total_records']}")
    print(f"Strict accuracy: {metrics['strict_accuracy']:.2%}")
    print(f"Category accuracy: {metrics['category_accuracy']:.2%}")
    print(f"Priority accuracy: {metrics['priority_accuracy']:.2%}")
    print(f"Route accuracy: {metrics['route_accuracy']:.2%}")
    print(f"Human review accuracy: {metrics['review_accuracy']:.2%}")
    return 0


if __name__ == "__main__":
    raise SystemExit(run())
