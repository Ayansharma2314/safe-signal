from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from ..models import Incident, IncidentEvent, utcnow


def add_event(
    session: Session,
    incident: Incident,
    action: str,
    message: str,
    *,
    actor: str = "system",
    actor_kind: str = "system",
    detail: dict[str, Any] | None = None,
) -> IncidentEvent:
    event = IncidentEvent(
        incident_id=incident.id,
        actor=actor,
        actor_kind=actor_kind,
        action=action,
        message=message,
        detail=detail or {},
        created_at=utcnow(),
    )
    session.add(event)
    return event
