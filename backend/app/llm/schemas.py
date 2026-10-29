from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class LLMPeople(BaseModel):
    model_config = ConfigDict(extra="ignore")

    count: int | None = None
    bucket: Literal["none", "one_to_three", "four_to_ten", "more_than_ten", "unknown"] | None = None
    trapped: bool | None = None
    injuries_reported: bool | None = None


class LLMSignal(BaseModel):
    model_config = ConfigDict(extra="ignore")

    flag: str
    evidence: str = ""


class LLMExtraction(BaseModel):
    """Only factual extraction fields. Priority fields are intentionally absent."""

    model_config = ConfigDict(extra="ignore")

    title: str | None = None
    category: str | None = None
    location_text: str | None = None
    mode: str | None = None
    people: LLMPeople = Field(default_factory=LLMPeople)
    hazards: list[str] = Field(default_factory=list)
    signals: list[LLMSignal] = Field(default_factory=list)
    is_ongoing: bool | None = None
    needs_emergency_services: bool | None = None
    uncertainties: list[str] = Field(default_factory=list)


class LLMBriefItem(BaseModel):
    model_config = ConfigDict(extra="ignore")

    label: str
    detail: str = ""


class LLMBrief(BaseModel):
    model_config = ConfigDict(extra="ignore")

    summary: str = ""
    checklist: list[LLMBriefItem] = Field(default_factory=list)
    uncertainties: list[str] = Field(default_factory=list)
