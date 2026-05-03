from __future__ import annotations

from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field, ValidationError, field_validator
from typing_extensions import TypedDict

Category = Literal[
    "BOOKING",
    "QUOTE",
    "COMPLAINT",
    "EMERGENCY",
    "BILLING",
    "OUT_OF_SCOPE",
]
Priority = Literal["P1", "P2", "P3"]
RouteTo = Literal[
    "Dispatch",
    "Sales",
    "Accounts",
    "Customer Care",
    "Customer Care + Accounts",
]


class TriageOutput(BaseModel):
    id: str
    category: Category
    priority: Priority
    route_to: RouteTo
    needs_human_review: bool
    draft_reply: str = Field(default="")
    reasoning: str

    @field_validator("draft_reply")
    @classmethod
    def reply_not_empty(cls, value: str) -> str:
        return value.strip()

    @field_validator("reasoning")
    @classmethod
    def reasoning_not_empty(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("reasoning cannot be empty")
        return value.strip()


class TriageState(TypedDict, total=False):
    message: Dict[str, Any]
    signals: Dict[str, Any]
    category: Category
    priority: Priority
    route_to: RouteTo
    needs_human_review: bool
    draft_reply: str
    reasoning: str
    validation_errors: List[str]
    llm_enabled: bool
    llm: Any


def validate_triage_output(payload: Dict[str, Any]) -> tuple[Optional[TriageOutput], List[str]]:
    try:
        output = TriageOutput(**payload)
        return output, []
    except ValidationError as exc:
        errors = [f"{'.'.join(str(x) for x in err['loc'])}: {err['msg']}" for err in exc.errors()]
        return None, errors
