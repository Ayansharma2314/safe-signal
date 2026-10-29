"""Human-in-the-loop workflow actions.

Every mutation writes an audit event. Nothing here dispatches resources or
touches traffic infrastructure; those keys do not exist in the codebase.
"""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..llm.briefs import brief_to_json, generate_brief
from ..models import ChecklistItem, DuplicateLink, Incident, Report, utcnow
from .audit import add_event
from .pipeline import recompute_incident
from .taxonomy import (
    BAND_META,
    PEOPLE_RAW,
    RESOLUTION_CODES,
    Band,
    Status,
    worst_severity,
)


class WorkflowError(Exception):
    """Raised for invalid operator actions; mapped to HTTP 400 by the API."""


def _now() -> datetime:
    return datetime.now(timezone.utc)


def acknowledge_incident(session: Session, incident: Incident, actor: str, note: str | None = None) -> Incident:
    if incident.status != Status.new:
        raise WorkflowError(f"Only new incidents can be acknowledged (current status: {incident.status}).")
    incident.status = Status.acknowledged
    incident.updated_at = _now()
    add_event(
        session,
        incident,
        "incident.acknowledged",
        "Incident acknowledged by operator." if not note else f"Incident acknowledged: {note.strip()}",
        actor=actor,
        actor_kind="operator",
        detail={"note": note},
    )
    return incident


def start_response(session: Session, incident: Incident, actor: str, note: str | None = None) -> Incident:
    if incident.status == Status.merged:
        raise WorkflowError("Merged incidents cannot change status.")
    if incident.status not in (Status.new, Status.acknowledged):
        raise WorkflowError(f"Cannot start a response from status {incident.status}.")
    incident.status = Status.in_progress
    incident.updated_at = _now()
    add_event(
        session,
        incident,
        "incident.in_progress",
        "Response coordination started." if not note else f"Response coordination started: {note.strip()}",
        actor=actor,
        actor_kind="operator",
        detail={"note": note},
    )
    return incident


def resolve_incident(
    session: Session,
    incident: Incident,
    *,
    code: str,
    note: str,
    actor: str,
) -> Incident:
    if incident.status == Status.merged:
        raise WorkflowError("Merged incidents cannot be resolved directly.")
    if incident.status == Status.resolved:
        raise WorkflowError("Incident is already resolved.")
    if code not in RESOLUTION_CODES:
        raise WorkflowError(f"Unknown resolution code: {code}")
    if len(note.strip()) < 4:
        raise WorkflowError("A resolution note of at least 4 characters is required.")

    incident.status = Status.resolved
    incident.resolution_code = code
    incident.resolution_note = note.strip()
    incident.resolved_at = _now()
    incident.updated_at = _now()
    add_event(
        session,
        incident,
        "incident.resolved",
        f"Resolved — {RESOLUTION_CODES[code]}. {note.strip()}",
        actor=actor,
        actor_kind="operator",
        detail={"resolution_code": code, "note": note.strip()},
    )
    return incident


def reopen_incident(session: Session, incident: Incident, *, note: str, actor: str) -> Incident:
    if incident.status != Status.resolved:
        raise WorkflowError("Only resolved incidents can be reopened.")
    if len(note.strip()) < 4:
        raise WorkflowError("A reopen note of at least 4 characters is required.")
    previous = {
        "resolution_code": incident.resolution_code,
        "resolution_note": incident.resolution_note,
        "resolved_at": incident.resolved_at.isoformat() if incident.resolved_at else None,
    }
    incident.status = Status.in_progress
    incident.resolution_code = None
    incident.resolution_note = None
    incident.resolved_at = None
    incident.updated_at = _now()
    add_event(
        session,
        incident,
        "incident.reopened",
        f"Incident reopened: {note.strip()}",
        actor=actor,
        actor_kind="operator",
        detail={"note": note.strip(), "previous_resolution": previous},
    )
    return incident


def override_priority(
    session: Session,
    incident: Incident,
    *,
    band: str,
    reason: str,
    actor: str,
) -> Incident:
    if band not in {member.value for member in Band}:
        raise WorkflowError(f"Unknown priority band: {band}")
    if len(reason.strip()) < 8:
        raise WorkflowError("An override reason of at least 8 characters is required.")

    previous_effective = incident.priority_override_band or incident.priority_band
    incident.priority_override_band = band
    incident.priority_override_reason = reason.strip()
    incident.priority_override_by = actor
    incident.priority_override_at = _now()
    incident.updated_at = _now()
    add_event(
        session,
        incident,
        "priority.overridden",
        f"Priority changed from {previous_effective} to {band} by operator. Reason: {reason.strip()}",
        actor=actor,
        actor_kind="operator",
        detail={
            "from": previous_effective,
            "to": band,
            "band_label": BAND_META.get(band, {}).get("label", band),
            "reason": reason.strip(),
            "computed_band": incident.priority_band,
            "computed_score": incident.priority_score,
        },
    )
    return incident


def clear_priority_override(session: Session, incident: Incident, actor: str) -> Incident:
    if not incident.priority_override_band:
        raise WorkflowError("This incident has no priority override.")
    previous = incident.priority_override_band
    incident.priority_override_band = None
    incident.priority_override_reason = None
    incident.priority_override_by = None
    incident.priority_override_at = None
    incident.updated_at = _now()
    add_event(
        session,
        incident,
        "priority.override_cleared",
        f"Priority override {previous} removed; deterministic band {incident.priority_band} restored.",
        actor=actor,
        actor_kind="operator",
        detail={"from": previous, "restored": incident.priority_band},
    )
    return incident


def _people_bucket_max(left: str, right: str) -> str:
    return left if PEOPLE_RAW.get(left, 0) >= PEOPLE_RAW.get(right, 0) else right


def merge_incidents(
    session: Session,
    *,
    source: Incident,
    target: Incident,
    actor: str,
    score: float | None = None,
) -> Incident:
    if source.id == target.id:
        raise WorkflowError("An incident cannot be merged into itself.")
    if target.status == Status.merged:
        raise WorkflowError("The target incident is already merged elsewhere.")
    if source.status == Status.merged:
        raise WorkflowError("The source incident is already merged.")

    for report in list(source.reports):
        report.incident = target

    target.severity = worst_severity(target.severity, source.severity)
    target.people_bucket = _people_bucket_max(target.people_bucket, source.people_bucket)
    target.people_trapped = target.people_trapped or source.people_trapped
    target.injuries_reported = target.injuries_reported or source.injuries_reported
    target.is_ongoing = target.is_ongoing or source.is_ongoing
    target.needs_emergency_services = target.needs_emergency_services or source.needs_emergency_services
    target.hazards = sorted({*(target.hazards or []), *(source.hazards or [])})
    target.flags = sorted({*(target.flags or []), *(source.flags or [])})
    if target.people_count is None:
        target.people_count = source.people_count

    if target.location_precision == "approximate" and source.location_precision in ("exact", "landmark"):
        target.lat = source.lat
        target.lon = source.lon
        target.location_label = source.location_label
        target.location_precision = source.location_precision
        target.location_sensitivity = source.location_sensitivity
        target.location_text = source.location_text
        target.extraction = {
            **(target.extraction or {}),
            "location_confidence": (source.extraction or {}).get("location_confidence", 0.8),
            "location_precision": source.location_precision,
        }

    source.status = Status.merged
    source.merged_into_id = target.id
    source.updated_at = _now()

    # Re-point suggestions that referenced the merged incident.
    for link in session.scalars(
        select(DuplicateLink).where(
            DuplicateLink.candidate_id == source.id, DuplicateLink.status == "suggested"
        )
    ):
        if link.incident_id == target.id:
            link.status = "rejected"
            link.decided_by = actor
            link.decided_at = _now()
        else:
            link.candidate_id = target.id
    for link in session.scalars(
        select(DuplicateLink).where(
            DuplicateLink.incident_id == source.id, DuplicateLink.status == "suggested"
        )
    ):
        link.status = "rejected"
        link.decided_by = actor
        link.decided_at = _now()

    session.flush()
    count = len(
        list(session.scalars(select(Report).where(Report.incident_id == target.id)))
    )
    recompute_incident(target, report_count=max(1, count))

    add_event(
        session,
        target,
        "incident.merged_in",
        f"Absorbed {source.ref} as a duplicate"
        + (f" ({score * 100:.0f}% match)." if score is not None else "."),
        actor=actor,
        actor_kind="operator",
        detail={"merged_ref": source.ref, "merged_id": source.id, "score": score},
    )
    add_event(
        session,
        source,
        "incident.merged",
        f"Merged into {target.ref} after operator review.",
        actor=actor,
        actor_kind="operator",
        detail={"merged_into": target.ref, "merged_into_id": target.id, "score": score},
    )
    session.expire(target, ["reports"])
    return target


def decide_duplicate(
    session: Session,
    *,
    incident: Incident,
    link_id: int,
    accept: bool,
    actor: str,
) -> dict:
    link = session.get(DuplicateLink, link_id)
    if link is None or incident.id not in (link.incident_id, link.candidate_id):
        raise WorkflowError("Duplicate suggestion not found for this incident.")
    if link.status != "suggested":
        raise WorkflowError(f"This suggestion has already been {link.status}.")
    if link.incident_id == link.candidate_id:
        raise WorkflowError("Invalid duplicate link.")

    link.status = "accepted" if accept else "rejected"
    link.decided_by = actor
    link.decided_at = _now()

    if accept:
        source = session.get(Incident, link.incident_id)
        target = session.get(Incident, link.candidate_id)
        if source is None or target is None:
            raise WorkflowError("Linked incident no longer exists.")
        merged = merge_incidents(session, source=source, target=target, actor=actor, score=link.score)
        return {"status": "accepted", "merged_into": merged.ref, "merged_into_id": merged.id, "target": merged}

    add_event(
        session,
        incident,
        "duplicate.rejected",
        f"Possible duplicate {link.candidate.ref if link.incident_id == incident.id else link.incident.ref} rejected by operator.",
        actor=actor,
        actor_kind="operator",
        detail={"link_id": link.id, "score": link.score},
    )
    other_id = link.candidate_id if link.incident_id == incident.id else link.incident_id
    other = session.get(Incident, other_id)
    if other is not None:
        add_event(
            session,
            other,
            "duplicate.rejected",
            f"Operator confirmed this is not a duplicate of {incident.ref}.",
            actor=actor,
            actor_kind="operator",
            detail={"link_id": link.id, "score": link.score},
        )
    return {"status": "rejected", "link_id": link.id, "target": incident}


def generate_and_store_brief(session: Session, incident: Incident, actor: str) -> Incident:
    if incident.status == Status.merged:
        raise WorkflowError("Cannot generate a brief for a merged incident.")
    draft = generate_brief(incident)
    incident.ai_brief = brief_to_json(draft, generated_by=actor)

    existing = list(incident.checklist)
    for item in existing:
        if item.status == "suggested":
            session.delete(item)
    session.flush()
    remaining = [item for item in existing if item.status != "suggested"]
    start_position = (max((item.position for item in remaining), default=-1)) + 1

    for offset, entry in enumerate(draft.checklist):
        session.add(
            ChecklistItem(
                incident_id=incident.id,
                label=entry["label"],
                detail=entry.get("detail", ""),
                status="suggested",
                source=draft.source,
                position=start_position + offset,
            )
        )

    incident.updated_at = _now()
    add_event(
        session,
        incident,
        "brief.generated",
        f"{'LLM' if draft.source == 'llm' else 'Template'} brief drafted with {len(draft.checklist)} checklist suggestions. Awaiting review.",
        actor=actor,
        actor_kind="operator",
        detail={
            "source": draft.source,
            "model": draft.model,
            "error": draft.error,
            "prompt_version": draft.prompt_version,
        },
    )
    session.flush()
    session.expire(incident, ["checklist"])
    return incident


def update_checklist_item(
    session: Session,
    incident: Incident,
    item_id: int,
    *,
    status: str,
    actor: str,
) -> ChecklistItem:
    if status not in {"suggested", "approved", "done"}:
        raise WorkflowError(f"Unknown checklist status: {status}")
    item = next((entry for entry in incident.checklist if entry.id == item_id), None)
    if item is None:
        raise WorkflowError("Checklist item not found.")
    if status == "done" and item.status == "suggested" and item.source != "operator":
        raise WorkflowError("Approve this suggested item before marking it done.")

    item.status = status
    item.completed_at = _now() if status == "done" else None
    incident.updated_at = _now()
    labels = {"approved": "approved", "done": "completed", "suggested": "returned to suggested"}
    add_event(
        session,
        incident,
        f"checklist.{status}",
        f"Checklist item {labels[status]}: “{item.label}”",
        actor=actor,
        actor_kind="operator",
        detail={"item_id": item.id, "status": status},
    )
    return item


def add_checklist_item(
    session: Session,
    incident: Incident,
    *,
    label: str,
    detail: str,
    actor: str,
) -> ChecklistItem:
    label = label.strip()
    if len(label) < 3:
        raise WorkflowError("Checklist label must be at least 3 characters.")
    position = max((item.position for item in incident.checklist), default=-1) + 1
    item = ChecklistItem(
        incident_id=incident.id,
        label=label[:120],
        detail=detail.strip()[:300],
        status="approved",
        source="operator",
        position=position,
    )
    session.add(item)
    incident.updated_at = _now()
    add_event(
        session,
        incident,
        "checklist.added",
        f"Operator added checklist item: “{label[:120]}”",
        actor=actor,
        actor_kind="operator",
    )
    session.flush()
    return item
