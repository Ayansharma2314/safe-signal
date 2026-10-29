"""Request and response contracts for the SafeSignal API."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.domain import (
    EventType,
    IncidentStatus,
    Severity,
    SourceType,
)


class IncidentCreate(BaseModel):
    raw_text: str = Field(min_length=8, max_length=4000)
    source_type: SourceType = SourceType.OPERATOR
    source_name: str | None = Field(default=None, max_length=120)
    reporter_name: str | None = Field(default=None, max_length=120)
    channel: str | None = Field(default=None, max_length=40)
    location_name: str | None = Field(default=None, max_length=160)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)

    @model_validator(mode="after")
    def validate_coordinates(self) -> "IncidentCreate":
        if (self.latitude is None) != (self.longitude is None):
            raise ValueError("Latitude and longitude must be supplied together.")
        return self


class IncidentUpdate(BaseModel):
    status: IncidentStatus | None = None
    operator_notes: str | None = Field(default=None, max_length=3000)
    actor: str = Field(default="Operator on duty", min_length=2, max_length=120)

    @model_validator(mode="after")
    def require_change(self) -> "IncidentUpdate":
        if self.status is None and self.operator_notes is None:
            raise ValueError("Provide a status and/or operator notes.")
        return self


class DuplicateReview(BaseModel):
    decision: Literal["confirm", "dismiss"]
    reviewer: str = Field(default="Operator on duty", min_length=2, max_length=120)


class PriorityFactorRead(BaseModel):
    key: str
    label: str
    points: float
    max_points: int
    explanation: str
    items: list[str] = Field(default_factory=list)


class DuplicateReasonRead(BaseModel):
    key: str
    label: str
    points: float
    max_points: int
    detail: str


class DuplicateCandidateRead(BaseModel):
    id: str
    incident_id: str
    candidate_id: str
    candidate_reference: str
    candidate_summary: str
    candidate_location_name: str | None = None
    candidate_priority_level: str
    candidate_status: str
    candidate_source_type: str
    candidate_created_at: datetime
    score: float
    reasons: list[DuplicateReasonRead]
    status: str
    created_at: datetime
    reviewed_at: datetime | None = None
    reviewed_by: str | None = None


class IncidentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    reference: str
    created_at: datetime
    updated_at: datetime
    last_human_action_at: datetime | None = None

    source_type: str
    source_label: str
    source_name: str
    reporter_name: str | None = None
    channel: str | None = None
    raw_text: str

    status: str
    status_label: str
    operator_notes: str | None = None
    resolved_at: datetime | None = None

    location_name: str | None = None
    latitude: float | None = None
    longitude: float | None = None

    event_type: str
    event_type_label: str
    severity: str
    severity_label: str
    summary: str
    hazards: list[str] = Field(default_factory=list)
    people_affected: int
    checklist: list[str] = Field(default_factory=list)
    uncertainties: list[str] = Field(default_factory=list)

    extraction_method: str
    extraction_method_label: str
    extraction_confidence: float
    model_name: str | None = None

    priority_score: int
    priority_level: str
    priority_label: str
    priority_factors: list[PriorityFactorRead]

    duplicate_of_id: str | None = None
    duplicate_of_reference: str | None = None
    is_duplicate: bool = False
    duplicate_candidates: list[DuplicateCandidateRead] = Field(default_factory=list)
    pending_duplicate_count: int = 0


class IncidentListResponse(BaseModel):
    items: list[IncidentRead]
    total: int
    limit: int
    offset: int


class AuditEventRead(BaseModel):
    id: int
    incident_id: str | None = None
    incident_reference: str | None = None
    action: str
    summary: str
    actor: str
    details: dict[str, Any]
    created_at: datetime


class LLMRunRead(BaseModel):
    id: int
    incident_id: str | None = None
    incident_reference: str | None = None
    operation: str
    provider_host: str
    model: str
    status: str
    latency_ms: int
    input_preview: str
    output_preview: str
    error: str | None = None
    prompt_version: str
    created_at: datetime


class AuditResponse(BaseModel):
    events: list[AuditEventRead]
    llm_runs: list[LLMRunRead]


class SourceCount(BaseModel):
    source_type: str
    label: str
    count: int


class PriorityCount(BaseModel):
    level: str
    label: str
    count: int


class DashboardSummary(BaseModel):
    open_total: int
    immediate_total: int
    pending_duplicate_reviews: int
    awaiting_acknowledgement: int
    responding_total: int
    resolved_today: int
    location_unresolved: int
    source_counts: list[SourceCount]
    priority_counts: list[PriorityCount]
    generated_at: datetime


class LocationOption(BaseModel):
    name: str
    latitude: float
    longitude: float
    exposure_tags: list[str]


class LabelOption(BaseModel):
    value: str
    label: str


class LLMStatus(BaseModel):
    mode: Literal["external", "offline"]
    configured: bool
    enabled: bool
    model: str
    provider_host: str
    prompt_version: str
    timeout_seconds: float
    allowed_operations: list[str]
    note: str


class DuplicatePolicy(BaseModel):
    candidate_threshold: float
    auto_review_threshold: float
    window_hours: int
    note: str


class SystemInfo(BaseModel):
    app_name: str
    version: str
    environment: str
    disclaimer: str
    llm: LLMStatus
    duplicate_policy: DuplicatePolicy
    scoring_formula: dict[str, Any]
    map_center: dict[str, float]
    locations: list[LocationOption]
    event_types: list[LabelOption]
    statuses: list[LabelOption]
    severities: list[LabelOption]
    sources: list[LabelOption]


class HealthResponse(BaseModel):
    status: str
    app: str
    version: str
    database: str
    llm_mode: str


class MessageResponse(BaseModel):
    message: str


# Convenience aliases used by routers / tests.
EventTypeOption = LabelOption
SeverityOption = LabelOption
StatusOption = LabelOption
SourceOption = LabelOption
