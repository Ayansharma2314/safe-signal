from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from ..db import get_db
from ..domain.audit import add_event
from ..domain.taxonomy import RESOLUTION_CODES, STATUS_META, Status, band_for_score
from ..domain.workflow import (
    WorkflowError,
    acknowledge_incident,
    add_checklist_item,
    clear_priority_override,
    decide_duplicate,
    generate_and_store_brief,
    override_priority,
    reopen_incident,
    resolve_incident,
    start_response,
    update_checklist_item,
)
from ..models import Incident, IncidentEvent, utcnow
from ..serializers import serialize_event, serialize_incident, sort_incidents
from .deps import find_incident, get_actor
from .schemas import (
    ChecklistCreateRequest,
    ChecklistUpdateRequest,
    PriorityOverrideRequest,
    ReopenRequest,
    ResolveRequest,
    StatusRequest,
)

router = APIRouter(tags=["incidents"])

ACTIVE_STATUSES = (Status.new, Status.acknowledged, Status.in_progress)


def _detail(session: Session, incident: Incident) -> dict:
    return {"incident": serialize_incident(session, incident, detail=True)}


@router.get("/incidents")
def list_incidents(
    status: str = "active",
    priority: str = "all",
    category: str | None = None,
    q: str | None = None,
    limit: int = 100,
    offset: int = 0,
    session: Session = Depends(get_db),
) -> dict:
    limit = max(1, min(limit, 200))
    offset = max(0, offset)

    stmt = select(Incident)
    if status == "active":
        stmt = stmt.where(Incident.status.in_(ACTIVE_STATUSES))
    elif status != "all":
        statuses = [part.strip() for part in status.split(",") if part.strip()]
        valid = {member.value for member in Status}
        if any(item not in valid for item in statuses):
            raise HTTPException(status_code=400, detail="Invalid status filter")
        stmt = stmt.where(Incident.status.in_(statuses))

    if category and category != "all":
        stmt = stmt.where(Incident.category == category)
    if q:
        needle = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                Incident.title.ilike(needle),
                Incident.summary.ilike(needle),
                Incident.ref.ilike(needle),
                Incident.location_label.ilike(needle),
            )
        )

    incidents = sort_incidents(list(session.scalars(stmt)))
    if priority and priority != "all":
        incidents = [
            incident
            for incident in incidents
            if (incident.priority_override_band or incident.priority_band) == priority
        ]

    total = len(incidents)
    page = incidents[offset : offset + limit]
    return {
        "items": [serialize_incident(session, incident) for incident in page],
        "total": total,
        "limit": limit,
        "offset": offset,
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }


@router.get("/incidents/{key}")
def get_incident(key: str, session: Session = Depends(get_db)) -> dict:
    incident = find_incident(session, key)
    return _detail(session, incident)


@router.get("/incidents/{key}/audit")
def get_audit(key: str, session: Session = Depends(get_db)) -> dict:
    incident = find_incident(session, key)
    events = list(
        session.scalars(
            select(IncidentEvent)
            .where(IncidentEvent.incident_id == incident.id)
            .order_by(IncidentEvent.created_at.asc(), IncidentEvent.id.asc())
        )
    )
    return {
        "incident_id": incident.id,
        "ref": incident.ref,
        "items": [serialize_event(event) for event in events],
    }


@router.post("/incidents/{key}/status")
def change_status(
    key: str,
    payload: StatusRequest,
    session: Session = Depends(get_db),
    actor: str = Depends(get_actor),
) -> dict:
    incident = find_incident(session, key)
    if payload.status == "acknowledged":
        acknowledge_incident(session, incident, actor, payload.note)
    else:
        start_response(session, incident, actor, payload.note)
    session.commit()
    session.expire_all()
    return _detail(session, find_incident(session, key))


@router.post("/incidents/{key}/resolve")
def resolve(
    key: str,
    payload: ResolveRequest,
    session: Session = Depends(get_db),
    actor: str = Depends(get_actor),
) -> dict:
    incident = find_incident(session, key)
    resolve_incident(session, incident, code=payload.code, note=payload.note, actor=actor)
    session.commit()
    session.expire_all()
    return _detail(session, find_incident(session, key))


@router.post("/incidents/{key}/reopen")
def reopen(
    key: str,
    payload: ReopenRequest,
    session: Session = Depends(get_db),
    actor: str = Depends(get_actor),
) -> dict:
    incident = find_incident(session, key)
    reopen_incident(session, incident, note=payload.note, actor=actor)
    session.commit()
    session.expire_all()
    return _detail(session, find_incident(session, key))


@router.post("/incidents/{key}/priority-override")
def set_priority_override(
    key: str,
    payload: PriorityOverrideRequest,
    session: Session = Depends(get_db),
    actor: str = Depends(get_actor),
) -> dict:
    incident = find_incident(session, key)
    override_priority(session, incident, band=payload.band, reason=payload.reason, actor=actor)
    session.commit()
    session.expire_all()
    return _detail(session, find_incident(session, key))


@router.delete("/incidents/{key}/priority-override")
def remove_priority_override(
    key: str,
    session: Session = Depends(get_db),
    actor: str = Depends(get_actor),
) -> dict:
    incident = find_incident(session, key)
    clear_priority_override(session, incident, actor)
    session.commit()
    session.expire_all()
    return _detail(session, find_incident(session, key))


@router.post("/incidents/{key}/duplicates/{link_id}/{decision}")
def decide_duplicate_route(
    key: str,
    link_id: int,
    decision: str,
    session: Session = Depends(get_db),
    actor: str = Depends(get_actor),
) -> dict:
    if decision not in {"accept", "reject"}:
        raise HTTPException(status_code=400, detail="decision must be accept or reject")
    incident = find_incident(session, key)
    result = decide_duplicate(session, incident=incident, link_id=link_id, accept=decision == "accept", actor=actor)
    session.commit()
    session.expire_all()

    if decision == "accept":
        target = find_incident(session, str(result["merged_into_id"]))
        return {
            "decision": "accepted",
            "merged_into": result["merged_into"],
            "incident": serialize_incident(session, target, detail=True),
        }
    return {
        "decision": "rejected",
        "incident": serialize_incident(session, find_incident(session, key), detail=True),
    }


@router.post("/incidents/{key}/brief")
def generate_brief_route(
    key: str,
    session: Session = Depends(get_db),
    actor: str = Depends(get_actor),
) -> dict:
    incident = find_incident(session, key)
    generate_and_store_brief(session, incident, actor)
    session.commit()
    session.expire_all()
    return _detail(session, find_incident(session, key))


@router.patch("/incidents/{key}/checklist/{item_id}")
def update_checklist(
    key: str,
    item_id: int,
    payload: ChecklistUpdateRequest,
    session: Session = Depends(get_db),
    actor: str = Depends(get_actor),
) -> dict:
    incident = find_incident(session, key)
    update_checklist_item(session, incident, item_id, status=payload.status, actor=actor)
    session.commit()
    session.expire_all()
    return _detail(session, find_incident(session, key))


@router.post("/incidents/{key}/checklist")
def create_checklist_item(
    key: str,
    payload: ChecklistCreateRequest,
    session: Session = Depends(get_db),
    actor: str = Depends(get_actor),
) -> dict:
    incident = find_incident(session, key)
    add_checklist_item(session, incident, label=payload.label, detail=payload.detail, actor=actor)
    session.commit()
    session.expire_all()
    return _detail(session, find_incident(session, key))


@router.get("/meta/resolution-codes")
def resolution_codes() -> dict:
    return {"items": [{"code": code, "label": label} for code, label in RESOLUTION_CODES.items()]}
