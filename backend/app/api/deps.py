from __future__ import annotations

from fastapi import Header, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Incident


def get_actor(x_operator: str | None = Header(default=None, alias="X-Operator")) -> str:
    actor = (x_operator or "Operator").strip()[:80]
    return actor or "Operator"


def find_incident(session: Session, key: str) -> Incident:
    incident: Incident | None = None
    if key.isdigit():
        incident = session.get(Incident, int(key))
    if incident is None:
        incident = session.scalar(select(Incident).where(Incident.ref == key.strip().upper()))
    if incident is None:
        raise HTTPException(status_code=404, detail="Incident not found")
    return incident
