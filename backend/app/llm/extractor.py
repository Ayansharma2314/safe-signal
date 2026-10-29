from __future__ import annotations

from dataclasses import dataclass, field

from pydantic import ValidationError

from .client import chat_json
from .prompts import EXTRACTION_SYSTEM, extraction_user
from .schemas import LLMExtraction

# Fields that must never influence triage even if a model volunteers them.
FORBIDDEN_LLM_FIELDS = {
    "priority",
    "priority_score",
    "priority_band",
    "band",
    "severity",
    "severity_score",
    "urgency",
    "dispatch",
    "dispatch_recommendation",
    "traffic_control",
    "recommended_action",
    "score",
}


@dataclass
class ExtractionCall:
    ok: bool
    data: dict | None
    error: str | None
    model: str
    latency_ms: int
    ignored_fields: list[str] = field(default_factory=list)


def extract_with_llm(text: str) -> ExtractionCall:
    completion = chat_json(EXTRACTION_SYSTEM, extraction_user(text), max_tokens=800)
    if not completion.ok or completion.data is None:
        return ExtractionCall(
            ok=False,
            data=None,
            error=completion.error,
            model=completion.model,
            latency_ms=completion.latency_ms,
        )

    raw = completion.data
    allowed = set(LLMExtraction.model_fields)
    ignored = sorted(
        key for key in raw.keys() if key not in allowed or key.lower() in FORBIDDEN_LLM_FIELDS
    )

    try:
        parsed = LLMExtraction.model_validate(raw)
    except ValidationError as exc:
        return ExtractionCall(
            ok=False,
            data=None,
            error=f"Schema validation failed: {exc.errors()[:2]}",
            model=completion.model,
            latency_ms=completion.latency_ms,
            ignored_fields=ignored,
        )

    return ExtractionCall(
        ok=True,
        data=parsed.model_dump(),
        error=None,
        model=completion.model,
        latency_ms=completion.latency_ms,
        ignored_fields=ignored,
    )
