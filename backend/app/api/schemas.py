from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, model_validator

SourceLiteral = Literal["operator", "cctv", "sensor", "anpr", "crowd"]
SeverityLiteral = Literal["S1", "S2", "S3", "S4"]
BandLiteral = Literal["P1", "P2", "P3", "P4"]


class AlertIngestRequest(BaseModel):
    text: str = Field(min_length=8, max_length=2000)
    source: SourceLiteral = "operator"
    reporter: str | None = Field(default=None, max_length=80)
    location_text: str | None = Field(default=None, max_length=200)
    lat: float | None = Field(default=None, ge=-90, le=90)
    lon: float | None = Field(default=None, ge=-180, le=180)
    occurred_at: datetime | None = None
    people_hint: int | None = Field(default=None, ge=0, le=10000)
    severity_hint: SeverityLiteral | None = None
    client_ref: str | None = Field(default=None, max_length=120)

    @model_validator(mode="after")
    def validate_coordinates(self) -> "AlertIngestRequest":
        if (self.lat is None) != (self.lon is None):
            raise ValueError("lat and lon must be provided together")
        return self


class StatusRequest(BaseModel):
    status: Literal["acknowledged", "in_progress"]
    note: str | None = Field(default=None, max_length=500)


class ResolveRequest(BaseModel):
    code: Literal["resolved_on_scene", "false_alarm", "referred", "duplicate", "other"]
    note: str = Field(min_length=4, max_length=1000)


class ReopenRequest(BaseModel):
    note: str = Field(min_length=4, max_length=500)


class PriorityOverrideRequest(BaseModel):
    band: BandLiteral
    reason: str = Field(min_length=8, max_length=500)


class ChecklistUpdateRequest(BaseModel):
    status: Literal["suggested", "approved", "done"]


class ChecklistCreateRequest(BaseModel):
    label: str = Field(min_length=3, max_length=120)
    detail: str = Field(default="", max_length=300)
