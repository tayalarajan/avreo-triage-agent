from __future__ import annotations

from typing import Any, Dict, List, Tuple

import pandas as pd


CORE_FIELDS = ["category", "priority", "route_to", "needs_human_review"]


def compare_with_benchmark(
    predictions: List[Dict[str, Any]],
    benchmark: List[Dict[str, Any]],
) -> Tuple[pd.DataFrame, Dict[str, float]]:
    bench_by_id = {item["id"]: item for item in benchmark}

    rows: List[Dict[str, Any]] = []
    for pred in predictions:
        bid = pred["id"]
        bench = bench_by_id.get(bid, {})

        category_match = pred.get("category") == bench.get("category")
        priority_match = pred.get("priority") == bench.get("priority")
        route_match = pred.get("route_to") == bench.get("route_to")
        review_match = pred.get("needs_human_review") == bench.get("needs_human_review")

        mismatches = []
        if not category_match:
            mismatches.append("category")
        if not priority_match:
            mismatches.append("priority")
        if not route_match:
            mismatches.append("route_to")
        if not review_match:
            mismatches.append("needs_human_review")

        strict_match = category_match and priority_match and route_match and review_match
        mismatched_fields = ",".join(mismatches)
        matched_fields_count = int(category_match) + int(priority_match) + int(route_match) + int(review_match)

        rows.append(
            {
                "id": bid,
                "predicted_category": pred.get("category"),
                "benchmark_category": bench.get("category"),
                "category_match": category_match,
                "predicted_priority": pred.get("priority"),
                "benchmark_priority": bench.get("priority"),
                "priority_match": priority_match,
                "predicted_route_to": pred.get("route_to"),
                "benchmark_route_to": bench.get("route_to"),
                "route_match": route_match,
                "predicted_needs_human_review": pred.get("needs_human_review"),
                "benchmark_needs_human_review": bench.get("needs_human_review"),
                "review_match": review_match,
                "matched_fields_count": matched_fields_count,
                "total_fields": 4,
                "strict_record_match": strict_match,
                "mismatched_fields": mismatched_fields,
                "notes": "match" if not mismatches else f"mismatch: {', '.join(mismatches)}",
            }
        )

    df = pd.DataFrame(rows)
    strict = df["strict_record_match"].mean()
    strict_count = int(df["strict_record_match"].sum())
    total = int(len(df))
    mismatch_ids = df.loc[~df["strict_record_match"], "id"].tolist()

    metrics = {
        "total_records": total,
        "strict_record_matches": strict_count,
        "strict_record_mismatches": total - strict_count,
        "strict_accuracy": float(strict),
        "category_accuracy": float(df["category_match"].mean()),
        "priority_accuracy": float(df["priority_match"].mean()),
        "route_accuracy": float(df["route_match"].mean()),
        "review_accuracy": float(df["review_match"].mean()),
        "mismatch_ids": mismatch_ids,
    }

    return df, metrics
