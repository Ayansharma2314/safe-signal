from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class Incident(Base):
    __tablename__ = "incidents"

    id: Mapped[int] = mapped_column(primary_key=True)
    ref: Mapped[str] = mapped_column(String(24), unique=True, index=True)
    title: Mapped[str] = mapped_column(String(160))
    summary: Mapped[str] = mapped_column(Text, default="")

    category: Mapped[str] = mapped_column(String(32), index=True)
    severity: Mapped[str] = mapped_column(String(2), index=True)
    status: Mapped[str] = mapped_column(String(16), default="new", index=True)
    mode: Mapped[str] = mapped_column(String(24), default="unknown")

    # Deterministic priority output (never written by the LLM).
    priority_score: Mapped[int] = mapped_column(Integer, default=0)
    priority_band: Mapped[str] = mapped_column(String(2), default="P4", index=True)
    score_breakdown: Mapped[dict] = mapped_column(JSON, default=dict)
    confidence: Mapped[float] = mapped_column(Float, default=0.5)
    confidence_detail: Mapped[dict] = mapped_column(JSON, default=dict)

    lat: Mapped[float | None] = mapped_column(Float, nullable=True)
    lon: Mapped[float | None] = mapped_column(Float, nullable=True)
    location_text: Mapped[str] = mapped_column(String(240), default="")
    location_label: Mapped[str] = mapped_column(String(160), default="")
    location_precision: Mapped[str] = mapped_column(String(16), default="unknown")
    location_sensitivity: Mapped[float] = mapped_column(Float, default=0.5)

    people_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    people_bucket: Mapped[str] = mapped_column(String(20), default="unknown")
    people_trapped: Mapped[bool] = mapped_column(Boolean, default=False)
    injuries_reported: Mapped[bool] = mapped_column(Boolean, default=False)
    is_ongoing: Mapped[bool] = mapped_column(Boolean, default=True)
    needs_emergency_services: Mapped[bool] = mapped_column(Boolean, default=False)

    source: Mapped[str] = mapped_column(String(16), index=True)
    source_reliability: Mapped[float] = mapped_column(Float, default=0.7)
    hazards: Mapped[list] = mapped_column(JSON, default=list)
    flags: Mapped[list] = mapped_column(JSON, default=list)
    extraction: Mapped[dict] = mapped_column(JSON, default=dict)
    ai_brief: Mapped[dict] = mapped_column(JSON, default=dict)

    corroboration_count: Mapped[int] = mapped_column(Integer, default=1)

    # Human override of the deterministic priority. Kept separate from the
    # computed score so the original calculation remains auditable.
    priority_override_band: Mapped[str | None] = mapped_column(String(2), nullable=True)
    priority_override_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    priority_override_by: Mapped[str | None] = mapped_column(String(80), nullable=True)
    priority_override_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    resolution_code: Mapped[str | None] = mapped_column(String(32), nullable=True)
    resolution_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    merged_into_id: Mapped[int | None] = mapped_column(ForeignKey("incidents.id"), nullable=True)

    reported_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    occurred_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    reports: Mapped[list[Report]] = relationship(
        back_populates="incident", cascade="all, delete-orphan", order_by="Report.received_at"
    )
    events: Mapped[list[IncidentEvent]] = relationship(
        back_populates="incident", cascade="all, delete-orphan", order_by="IncidentEvent.id"
    )
    checklist: Mapped[list[ChecklistItem]] = relationship(
        back_populates="incident", cascade="all, delete-orphan", order_by="ChecklistItem.position"
    )
    duplicate_links: Mapped[list[DuplicateLink]] = relationship(
        back_populates="incident",
        cascade="all, delete-orphan",
        foreign_keys="DuplicateLink.incident_id",
        order_by="DuplicateLink.created_at",
    )

    __table_args__ = (
        Index("ix_incidents_status_band", "status", "priority_band"),
        Index("ix_incidents_lat_lon", "lat", "lon"),
    )


class Report(Base):
    __tablename__ = "reports"

    id: Mapped[int] = mapped_column(primary_key=True)
    incident_id: Mapped[int] = mapped_column(ForeignKey("incidents.id", ondelete="CASCADE"), index=True)
    raw_text: Mapped[str] = mapped_column(Text)
    source: Mapped[str] = mapped_column(String(16), index=True)
    reporter: Mapped[str | None] = mapped_column(String(80), nullable=True)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    extraction_method: Mapped[str] = mapped_column(String(24), default="rules")
    confidence: Mapped[float] = mapped_column(Float, default=0.5)
    client_ref: Mapped[str | None] = mapped_column(String(120), nullable=True)
    details: Mapped[dict] = mapped_column(JSON, default=dict)

    incident: Mapped[Incident] = relationship(back_populates="reports")

    __table_args__ = (
        UniqueConstraint("source", "client_ref", name="uq_reports_source_client_ref"),
    )


class IncidentEvent(Base):
    __tablename__ = "incident_events"

    id: Mapped[int] = mapped_column(primary_key=True)
    incident_id: Mapped[int] = mapped_column(ForeignKey("incidents.id", ondelete="CASCADE"), index=True)
    actor: Mapped[str] = mapped_column(String(80), default="system")
    actor_kind: Mapped[str] = mapped_column(String(16), default="system")
    action: Mapped[str] = mapped_column(String(64), index=True)
    message: Mapped[str] = mapped_column(Text, default="")
    detail: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)

    incident: Mapped[Incident] = relationship(back_populates="events")


class DuplicateLink(Base):
    __tablename__ = "duplicate_links"

    id: Mapped[int] = mapped_column(primary_key=True)
    incident_id: Mapped[int] = mapped_column(ForeignKey("incidents.id", ondelete="CASCADE"), index=True)
    candidate_id: Mapped[int] = mapped_column(ForeignKey("incidents.id", ondelete="CASCADE"), index=True)
    score: Mapped[float] = mapped_column(Float)
    reasons: Mapped[list] = mapped_column(JSON, default=list)
    status: Mapped[str] = mapped_column(String(16), default="suggested", index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    decided_by: Mapped[str | None] = mapped_column(String(80), nullable=True)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    incident: Mapped[Incident] = relationship(back_populates="duplicate_links", foreign_keys=[incident_id])
    candidate: Mapped[Incident] = relationship(foreign_keys=[candidate_id], lazy="joined")


class ChecklistItem(Base):
    __tablename__ = "checklist_items"

    id: Mapped[int] = mapped_column(primary_key=True)
    incident_id: Mapped[int] = mapped_column(ForeignKey("incidents.id", ondelete="CASCADE"), index=True)
    label: Mapped[str] = mapped_column(String(120))
    detail: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(16), default="suggested", index=True)
    source: Mapped[str] = mapped_column(String(16), default="template")
    position: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    incident: Mapped[Incident] = relationship(back_populates="checklist")
