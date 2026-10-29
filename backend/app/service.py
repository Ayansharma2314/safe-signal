"""Application services: ingestion pipeline, queries, duplicate review, audit."""

from __future__ import annotations

import random
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.config import Settings
from app.domain import (
    EVENT_TYPE_LABELS,
    EXTRACTION_METHOD_LABELS,
    PRIORITY_LABELS,
    SEVERITY_LABELS,
    SOURCE_LABELS,
    STATUS_LABELS,
    UNRESOLVED_STATUSES,
    EventType,
    IncidentStatus,
    SourceType,
)
from app.duplicates import duplicate_score
from app.extraction import (
    ExtractionResult,
    finish_rule_extraction,
    merge_llm_extraction,
    rule_extraction,
)
from app.llm import LLMClient
from app.models import AuditEvent, DuplicateCandidate, Incident, LLMRun, new_id
from app.scoring import calculate_priority
from app.schemas import (
    AuditEventRead,
    AuditResponse,
    DashboardSummary,
    DuplicateCandidateRead,
    DuplicateReasonRead,
    IncidentRead,
    LLMRunRead,
    PriorityCount,
    PriorityFactorRead,
    SourceCount,
)
from app.utils import truncate, utc_now


class NotFoundError(Exception):
    pass


class ConflictError(Exception):
    pass


class ValidationError(Exception):
    pass


class IncidentService:
    def __init__(self, settings: Settings, llm_client: LLMClient | None = None) -> None:
        self.settings = settings
        self.llm_client = llm_client or LLMClient(settings)

    # ------------------------------------------------------------------ ingest
    def ingest(
        self,
        db: Session,
        *,
        raw_text: str,
        source_type: str = SourceType.OPERATOR.value,
        source_name: str | None = None,
        reporter_name: str | None = None,
        channel: str | None = None,
        location_name: str | None = None,
        latitude: float | None = None,
        longitude: float | None = None,
        use_llm: bool = True,
        created_at: datetime | None = None,
    ) -> Incident:
        clean_text = raw_text.strip()
        if len(clean_text) < 8:
            raise ValidationError("The alert report is too short to triage.")
        if len(clean_text) > 4000:
            raise ValidationError("The alert report must be 4000 characters or fewer.")

        now = created_at or utc_now()
        source_value = str(source_type)
        source_label = (
            source_name
            or (
                "Operator console"
                if source_value == SourceType.OPERATOR.value
                else "Simulated IoT feed"
            )
        )

        rules = rule_extraction(clean_text, location_name, latitude, longitude)
        extraction: ExtractionResult = finish_rule_extraction(clean_text, rules)
        llm_result = None

        if use_llm and self.llm_client.configured:
            llm_result = self.llm_client.extract(clean_text)
            if llm_result and llm_result.payload is not None:
                extraction = merge_llm_extraction(
                    clean_text, rules, llm_result.payload, llm_result.model
                )
            else:
                extraction.method = "rules_fallback"

        priority = calculate_priority(
            severity=extraction.severity,
            people_affected=extraction.people_affected,
            hazards=extraction.hazards,
            location_name=extraction.location_name,
            event_type=extraction.event_type,
        )

        incident = Incident(
            id=new_id(),
            created_at=now,
            updated_at=now,
            source_type=source_value,
            source_name=truncate(source_label, 120),
            reporter_name=truncate(reporter_name, 120) if reporter_name else None,
            channel=channel,
            raw_text=clean_text,
            status=IncidentStatus.NEW.value,
            location_name=extraction.location_name,
            latitude=extraction.latitude,
            longitude=extraction.longitude,
            event_type=extraction.event_type,
            severity=extraction.severity,
            summary=extraction.summary,
            hazards=extraction.hazards,
            people_affected=extraction.people_affected,
            checklist=extraction.checklist,
            uncertainties=extraction.uncertainties,
            extraction_method=extraction.method,
            extraction_confidence=extraction.confidence,
            model_name=extraction.model_name,
            priority_score=priority.score,
            priority_level=priority.level,
            priority_factors=priority.factors,
        )
        db.add(incident)
        db.flush()

        self._record_audit(
            db,
            incident=incident,
            action="incident.ingested",
            summary=f"{incident.reference} ingested from {SOURCE_LABELS.get(source_value, source_value)}.",
            actor=source_label,
            details={
                "source_type": source_value,
                "extraction_method": extraction.method,
                "priority_level": priority.level,
                "priority_score": priority.score,
            },
            created_at=now,
        )

        if llm_result is not None:
            db.add(
                LLMRun(
                    incident_id=incident.id,
                    operation="extraction_summary_checklist",
                    provider_host=llm_result.provider_host,
                    model=llm_result.model,
                    status=llm_result.status,
                    latency_ms=llm_result.latency_ms,
                    input_preview=llm_result.input_preview,
                    output_preview=llm_result.output_preview,
                    error=llm_result.error,
                    created_at=now,
                )
            )
            if llm_result.status == "success":
                self._record_audit(
                    db,
                    incident=incident,
                    action="ai.extraction",
                    summary="LLM extraction validated; priority assigned locally.",
                    actor="SafeSignal pipeline",
                    details={
                        "model": llm_result.model,
                        "latency_ms": llm_result.latency_ms,
                        "validation": "facts checked against source evidence",
                    },
                    created_at=now,
                )
            else:
                self._record_audit(
                    db,
                    incident=incident,
                    action="ai.fallback",
                    summary="LLM call failed; deterministic offline extraction used.",
                    actor="SafeSignal pipeline",
                    details={"error": truncate(llm_result.error or "unknown error", 240)},
                    created_at=now,
                )

        matches = self._detect_duplicates(db, incident)
        if matches:
            for match in matches:
                db.add(
                    DuplicateCandidate(
                        id=new_id(),
                        incident_id=incident.id,
                        candidate_id=match[0].id,
                        score=match[1],
                        reasons=match[2],
                        status="pending",
                        created_at=now,
                    )
                )
            strongest = matches[0]
            self._record_audit(
                db,
                incident=incident,
                action="duplicate.candidate_detected",
                summary=(
                    f"Possible duplicate of {strongest[0].reference} "
                    f"({round(strongest[1])}% match); awaiting human review."
                ),
                actor="Duplicate detector",
                details={
                    "candidate_id": strongest[0].id,
                    "candidate_reference": strongest[0].reference,
                    "score": strongest[1],
                    "candidate_count": len(matches),
                },
                created_at=now,
            )

        db.commit()
        db.refresh(incident)
        return incident

    def _detect_duplicates(self, db: Session, incident: Incident) -> list[tuple[Incident, float, list[dict[str, Any]]]]:
        window_start = incident.created_at - timedelta(hours=self.settings.duplicate_window_hours)
        candidates = db.scalars(
            select(Incident)
            .where(
                Incident.id != incident.id,
                Incident.duplicate_of_id.is_(None),
                Incident.status != IncidentStatus.RESOLVED.value,
                Incident.created_at >= window_start,
                Incident.created_at <= incident.created_at,
            )
            .order_by(Incident.created_at.desc())
        ).all()
        matches: list[tuple[Incident, float, list[dict[str, Any]]]] = []
        for candidate in candidates:
            score, reasons = duplicate_score(
                event_type_a=incident.event_type,
                event_type_b=candidate.event_type,
                text_a=incident.raw_text,
                text_b=candidate.raw_text,
                lat_a=incident.latitude,
                lng_a=incident.longitude,
                name_a=incident.location_name,
                lat_b=candidate.latitude,
                lng_b=candidate.longitude,
                name_b=candidate.location_name,
                created_a=incident.created_at,
                created_b=candidate.created_at,
            )
            if score >= self.settings.duplicate_candidate_threshold:
                matches.append((candidate, score, reasons))
        matches.sort(key=lambda item: item[1], reverse=True)
        return matches[:5]

    # ------------------------------------------------------------------ queries
    def get_incident(self, db: Session, incident_id: str) -> Incident:
        incident = db.get(Incident, incident_id)
        if incident is None:
            raise NotFoundError("Incident not found.")
        return incident

    def list_incidents(
        self,
        db: Session,
        *,
        statuses: list[str] | None = None,
        priorities: list[str] | None = None,
        sources: list[str] | None = None,
        event_types: list[str] | None = None,
        query: str | None = None,
        include_duplicates: bool = False,
        limit: int = 100,
        offset: int = 0,
    ) -> tuple[list[IncidentRead], int]:
        stmt = select(Incident)
        if not include_duplicates:
            stmt = stmt.where(Incident.duplicate_of_id.is_(None))
        if statuses:
            stmt = stmt.where(Incident.status.in_(statuses))
        if priorities:
            stmt = stmt.where(Incident.priority_level.in_(priorities))
        if sources:
            stmt = stmt.where(Incident.source_type.in_(sources))
        if event_types:
            stmt = stmt.where(Incident.event_type.in_(event_types))
        if query:
            needle = f"%{query.strip()}%"
            stmt = stmt.where(
                or_(
                    Incident.reference.ilike(needle),
                    Incident.raw_text.ilike(needle),
                    Incident.summary.ilike(needle),
                    Incident.location_name.ilike(needle),
                )
            )
        filtered = stmt.subquery()
        total = db.scalar(select(func.count()).select_from(filtered)) or 0
        stmt = stmt.order_by(Incident.priority_score.desc(), Incident.created_at.desc())
        incidents = db.scalars(stmt.limit(limit).offset(offset)).all()
        return self.serialize_incidents(db, list(incidents)), total

    def serialize_incidents(self, db: Session, incidents: list[Incident]) -> list[IncidentRead]:
        if not incidents:
            return []
        ids = [incident.id for incident in incidents]
        links = db.scalars(
            select(DuplicateCandidate)
            .where(DuplicateCandidate.incident_id.in_(ids))
            .order_by(DuplicateCandidate.score.desc())
        ).all()
        candidate_ids = {link.candidate_id for link in links}
        candidates = {
            item.id: item
            for item in db.scalars(select(Incident).where(Incident.id.in_(candidate_ids))).all()
        } if candidate_ids else {}
        duplicate_of_ids = {incident.duplicate_of_id for incident in incidents if incident.duplicate_of_id}
        duplicate_of = {
            item.id: item
            for item in db.scalars(select(Incident).where(Incident.id.in_(duplicate_of_ids))).all()
        } if duplicate_of_ids else {}

        links_by_incident: dict[str, list[DuplicateCandidateRead]] = {incident_id: [] for incident_id in ids}
        for link in links:
            candidate = candidates.get(link.candidate_id)
            if candidate is None:
                continue
            links_by_incident[link.incident_id].append(
                DuplicateCandidateRead(
                    id=link.id,
                    incident_id=link.incident_id,
                    candidate_id=candidate.id,
                    candidate_reference=candidate.reference,
                    candidate_summary=truncate(candidate.summary, 220),
                    candidate_location_name=candidate.location_name,
                    candidate_priority_level=candidate.priority_level,
                    candidate_status=candidate.status,
                    candidate_source_type=candidate.source_type,
                    candidate_created_at=candidate.created_at,
                    score=round(link.score, 1),
                    reasons=[DuplicateReasonRead(**reason) for reason in (link.reasons or [])],
                    status=link.status,
                    created_at=link.created_at,
                    reviewed_at=link.reviewed_at,
                    reviewed_by=link.reviewed_by,
                )
            )

        results: list[IncidentRead] = []
        for incident in incidents:
            duplicate_reference = (
                duplicate_of[incident.duplicate_of_id].reference
                if incident.duplicate_of_id and incident.duplicate_of_id in duplicate_of
                else None
            )
            candidate_list = links_by_incident.get(incident.id, [])
            results.append(
                IncidentRead(
                    id=incident.id,
                    reference=incident.reference,
                    created_at=incident.created_at,
                    updated_at=incident.updated_at,
                    last_human_action_at=incident.last_human_action_at,
                    source_type=incident.source_type,
                    source_label=SOURCE_LABELS.get(incident.source_type, incident.source_type),
                    source_name=incident.source_name,
                    reporter_name=incident.reporter_name,
                    channel=incident.channel,
                    raw_text=incident.raw_text,
                    status=incident.status,
                    status_label=STATUS_LABELS.get(incident.status, incident.status),
                    operator_notes=incident.operator_notes,
                    resolved_at=incident.resolved_at,
                    location_name=incident.location_name,
                    latitude=incident.latitude,
                    longitude=incident.longitude,
                    event_type=incident.event_type,
                    event_type_label=EVENT_TYPE_LABELS.get(incident.event_type, incident.event_type),
                    severity=incident.severity,
                    severity_label=SEVERITY_LABELS.get(incident.severity, incident.severity),
                    summary=incident.summary,
                    hazards=incident.hazards or [],
                    people_affected=incident.people_affected,
                    checklist=incident.checklist or [],
                    uncertainties=incident.uncertainties or [],
                    extraction_method=incident.extraction_method,
                    extraction_method_label=EXTRACTION_METHOD_LABELS.get(
                        incident.extraction_method, incident.extraction_method
                    ),
                    extraction_confidence=round(incident.extraction_confidence, 2),
                    model_name=incident.model_name,
                    priority_score=incident.priority_score,
                    priority_level=incident.priority_level,
                    priority_label=PRIORITY_LABELS.get(incident.priority_level, incident.priority_level),
                    priority_factors=[
                        PriorityFactorRead(**factor) for factor in (incident.priority_factors or [])
                    ],
                    duplicate_of_id=incident.duplicate_of_id,
                    duplicate_of_reference=duplicate_reference,
                    is_duplicate=incident.duplicate_of_id is not None,
                    duplicate_candidates=candidate_list,
                    pending_duplicate_count=sum(1 for link in candidate_list if link.status == "pending"),
                )
            )
        return results

    def serialize_incident(self, db: Session, incident: Incident) -> IncidentRead:
        return self.serialize_incidents(db, [incident])[0]

    # ------------------------------------------------------------------ human actions
    def update_incident(
        self,
        db: Session,
        incident_id: str,
        *,
        status: str | None,
        operator_notes: str | None,
        actor: str,
    ) -> Incident:
        incident = self.get_incident(db, incident_id)
        now = utc_now()
        changed = False
        if status is not None and status != incident.status:
            previous = incident.status
            incident.status = status
            if status == IncidentStatus.RESOLVED.value:
                incident.resolved_at = now
            elif previous == IncidentStatus.RESOLVED.value:
                incident.resolved_at = None
            changed = True
            action = {
                IncidentStatus.NEW.value: "incident.reopened",
                IncidentStatus.ACKNOWLEDGED.value: "incident.acknowledged",
                IncidentStatus.RESPONDING.value: "incident.responding",
                IncidentStatus.RESOLVED.value: "incident.resolved",
            }.get(status, "incident.status_changed")
            summary = f"Status changed from {STATUS_LABELS.get(previous, previous)} to {STATUS_LABELS.get(status, status)}."
            self._record_audit(
                db,
                incident=incident,
                action=action,
                summary=summary,
                actor=actor,
                details={"from": previous, "to": status},
                created_at=now,
            )
        if operator_notes is not None and operator_notes != (incident.operator_notes or ""):
            incident.operator_notes = operator_notes.strip() or None
            changed = True
            self._record_audit(
                db,
                incident=incident,
                action="operator.notes_updated",
                summary="Operator notes updated.",
                actor=actor,
                details={"length": len(operator_notes)},
                created_at=now,
            )
        if not changed:
            return incident
        incident.last_human_action_at = now
        incident.updated_at = now
        db.commit()
        db.refresh(incident)
        return incident

    def review_duplicate(
        self,
        db: Session,
        incident_id: str,
        link_id: str,
        *,
        decision: str,
        reviewer: str,
    ) -> Incident:
        incident = self.get_incident(db, incident_id)
        link = db.get(DuplicateCandidate, link_id)
        if link is None or link.incident_id != incident_id:
            raise NotFoundError("Duplicate candidate not found.")
        if link.status != "pending":
            raise ConflictError("This duplicate candidate has already been reviewed.")
        candidate = db.get(Incident, link.candidate_id)
        if candidate is None:
            raise NotFoundError("The matched incident no longer exists.")

        now = utc_now()
        link.status = "confirmed" if decision == "confirm" else "dismissed"
        link.reviewed_at = now
        link.reviewed_by = reviewer
        incident.last_human_action_at = now
        incident.updated_at = now

        if decision == "confirm":
            canonical = candidate
            if candidate.duplicate_of_id:
                possible = db.get(Incident, candidate.duplicate_of_id)
                if possible is not None:
                    canonical = possible
            if canonical.id == incident.id:
                raise ConflictError("An incident cannot be merged into itself.")
            incident.duplicate_of_id = canonical.id
            self._record_audit(
                db,
                incident=incident,
                action="duplicate.confirmed",
                summary=f"Merged into {canonical.reference} after human review.",
                actor=reviewer,
                details={
                    "candidate_reference": candidate.reference,
                    "match_score": round(link.score, 1),
                },
                created_at=now,
            )
            self._record_audit(
                db,
                incident=canonical,
                action="duplicate.absorbed",
                summary=f"Duplicate alert {incident.reference} was linked to this incident.",
                actor=reviewer,
                details={"duplicate_reference": incident.reference, "match_score": round(link.score, 1)},
                created_at=now,
            )
        else:
            if incident.duplicate_of_id == candidate.id:
                incident.duplicate_of_id = None
            self._record_audit(
                db,
                incident=incident,
                action="duplicate.dismissed",
                summary=f"Possible duplicate of {candidate.reference} dismissed by operator.",
                actor=reviewer,
                details={"candidate_reference": candidate.reference, "match_score": round(link.score, 1)},
                created_at=now,
            )

        db.commit()
        db.refresh(incident)
        return incident

    # ------------------------------------------------------------------ dashboard / audit
    def dashboard(self, db: Session) -> DashboardSummary:
        active = (
            Incident.status.in_(UNRESOLVED_STATUSES),
            Incident.duplicate_of_id.is_(None),
        )
        open_total = db.scalar(select(func.count(Incident.id)).where(*active)) or 0
        immediate = db.scalar(
            select(func.count(Incident.id)).where(*active, Incident.priority_level == "P1")
        ) or 0
        awaiting = db.scalar(
            select(func.count(Incident.id)).where(
                *active, Incident.status == IncidentStatus.NEW.value
            )
        ) or 0
        responding = db.scalar(
            select(func.count(Incident.id)).where(
                *active, Incident.status == IncidentStatus.RESPONDING.value
            )
        ) or 0
        location_unresolved = db.scalar(
            select(func.count(Incident.id)).where(*active, Incident.latitude.is_(None))
        ) or 0
        pending_duplicates = db.scalar(
            select(func.count(DuplicateCandidate.id))
            .join(Incident, Incident.id == DuplicateCandidate.incident_id)
            .where(
                DuplicateCandidate.status == "pending",
                Incident.status.in_(UNRESOLVED_STATUSES),
                Incident.duplicate_of_id.is_(None),
            )
        ) or 0
        today_start = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
        resolved_today = db.scalar(
            select(func.count(Incident.id)).where(
                Incident.status == IncidentStatus.RESOLVED.value,
                Incident.resolved_at.is_not(None),
                Incident.resolved_at >= today_start,
            )
        ) or 0

        source_rows = db.execute(
            select(Incident.source_type, func.count(Incident.id)).where(*active).group_by(Incident.source_type)
        ).all()
        source_map = dict(source_rows)
        source_counts = [
            SourceCount(
                source_type=source,
                label=SOURCE_LABELS.get(source, source),
                count=source_map.get(source, 0),
            )
            for source in (SourceType.OPERATOR.value, SourceType.IOT_SIMULATED.value)
        ]
        priority_rows = db.execute(
            select(Incident.priority_level, func.count(Incident.id)).where(*active).group_by(Incident.priority_level)
        ).all()
        priority_map = dict(priority_rows)
        priority_counts = [
            PriorityCount(level=level, label=PRIORITY_LABELS[level], count=priority_map.get(level, 0))
            for level in ("P1", "P2", "P3", "P4")
        ]
        return DashboardSummary(
            open_total=open_total,
            immediate_total=immediate,
            pending_duplicate_reviews=pending_duplicates,
            awaiting_acknowledgement=awaiting,
            responding_total=responding,
            resolved_today=resolved_today,
            location_unresolved=location_unresolved,
            source_counts=source_counts,
            priority_counts=priority_counts,
            generated_at=utc_now(),
        )

    def audit_log(
        self, db: Session, *, limit: int = 100, incident_id: str | None = None
    ) -> AuditResponse:
        event_stmt = select(AuditEvent).order_by(AuditEvent.created_at.desc(), AuditEvent.id.desc())
        llm_stmt = select(LLMRun).order_by(LLMRun.created_at.desc(), LLMRun.id.desc())
        if incident_id:
            event_stmt = event_stmt.where(AuditEvent.incident_id == incident_id)
            llm_stmt = llm_stmt.where(LLMRun.incident_id == incident_id)
        events = db.scalars(event_stmt.limit(limit)).all()
        llm_runs = db.scalars(llm_stmt.limit(limit)).all()
        incident_ids = {event.incident_id for event in events if event.incident_id}
        incident_ids.update(run.incident_id for run in llm_runs if run.incident_id)
        references = {
            incident.id: incident.reference
            for incident in db.scalars(select(Incident).where(Incident.id.in_(incident_ids))).all()
        } if incident_ids else {}
        return AuditResponse(
            events=[
                AuditEventRead(
                    id=event.id,
                    incident_id=event.incident_id,
                    incident_reference=references.get(event.incident_id) if event.incident_id else None,
                    action=event.action,
                    summary=event.summary,
                    actor=event.actor,
                    details=event.details or {},
                    created_at=event.created_at,
                )
                for event in events
            ],
            llm_runs=[
                LLMRunRead(
                    id=run.id,
                    incident_id=run.incident_id,
                    incident_reference=references.get(run.incident_id) if run.incident_id else None,
                    operation=run.operation,
                    provider_host=run.provider_host,
                    model=run.model,
                    status=run.status,
                    latency_ms=run.latency_ms,
                    input_preview=run.input_preview,
                    output_preview=run.output_preview,
                    error=run.error,
                    prompt_version=run.prompt_version,
                    created_at=run.created_at,
                )
                for run in llm_runs
            ],
        )

    def _record_audit(
        self,
        db: Session,
        *,
        incident: Incident,
        action: str,
        summary: str,
        actor: str,
        details: dict[str, Any] | None = None,
        created_at: datetime | None = None,
    ) -> None:
        db.add(
            AuditEvent(
                incident_id=incident.id,
                action=action,
                summary=truncate(summary, 300),
                actor=truncate(actor, 120),
                details=details or {},
                created_at=created_at or utc_now(),
            )
        )

    # ------------------------------------------------------------------ simulation
    def simulate_iot(self, db: Session) -> Incident:
        template = random.choice(SIMULATION_TEMPLATES)
        return self.ingest(
            db,
            raw_text=template["raw_text"],
            source_type=SourceType.IOT_SIMULATED.value,
            source_name=template["source_name"],
            channel="IoT simulation",
            location_name=template["location_name"],
            latitude=template.get("latitude"),
            longitude=template.get("longitude"),
        )


SIMULATION_TEMPLATES: list[dict[str, Any]] = [
    {
        "source_name": "CAM-NG-02 (simulated)",
        "location_name": "North Gate",
        "raw_text": (
            "CAM-NG-02: Rear-end collision detected at North Gate. Two vehicles, hazard lights "
            "active, one northbound lane partially blocked. No audio distress detected."
        ),
    },
    {
        "source_name": "FLOW-TH-04 (simulated)",
        "location_name": "Harborview Transit Hub",
        "raw_text": (
            "FLOW-TH-04: Density alert at Harborview Transit Hub east entrance. Approximately "
            "120 people in the queuing area and movement rate is falling. No distress calls."
        ),
    },
    {
        "source_name": "WATER-ED-01 (simulated)",
        "location_name": "East Dock",
        "raw_text": (
            "WATER-ED-01: Storm drain overflow detected at East Dock. Water is covering the "
            "service lane; one delivery van is stalled with hazards on."
        ),
    },
    {
        "source_name": "SMOKE-BP-03 (simulated)",
        "location_name": "Beta Parking",
        "raw_text": (
            "SMOKE-BP-03: Smoke detected on level 2 of Beta Parking. Alarm active; no visible "
            "flames from the sensor. Occupancy estimate unavailable."
        ),
    },
    {
        "source_name": "ACCESS-RW-02 (simulated)",
        "location_name": "Riverside Walk",
        "raw_text": (
            "ACCESS-RW-02: Fallen sign reported across the Riverside Walk cycle path. The "
            "walkway is partly obstructed. No injuries detected."
        ),
    },
    {
        "source_name": "ELEC-WR-07 (simulated)",
        "location_name": "Warehouse Row",
        "raw_text": (
            "ELEC-WR-07: Downed power line reported beside the Warehouse Row service lane. "
            "Area is not yet isolated and access should be avoided."
        ),
    },
]
