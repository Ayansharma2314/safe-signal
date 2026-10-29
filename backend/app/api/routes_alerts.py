from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import get_db
from ..domain.pipeline import IngestInput, ingest_alert
from ..models import Incident
from ..serializers import serialize_incident
from .deps import get_actor
from .schemas import AlertIngestRequest

router = APIRouter(tags=["alerts"])


def _ingest_response(session: Session, outcome) -> dict:  # type: ignore[no-untyped-def]
    incident = outcome.incident
    extraction = outcome.extraction or incident.extraction or {}
    duplicate = None
    if outcome.auto_linked:
        duplicate = {
            "auto_linked": True,
            "of_ref": incident.ref,
            "score": outcome.duplicate_score,
            "reasons": outcome.duplicate_reasons,
        }
    elif outcome.duplicate_score is not None:
        duplicate = {
            "auto_linked": False,
            "score": outcome.duplicate_score,
            "reasons": outcome.duplicate_reasons,
        }
    return {
        "incident": serialize_incident(session, incident, detail=True),
        "created": outcome.created,
        "auto_linked": outcome.auto_linked,
        "idempotent_replay": outcome.idempotent_replay,
        "duplicate": duplicate,
        "warnings": outcome.warnings,
        "triage": {
            "extraction_method": extraction.get("method", "rules"),
            "model": extraction.get("model"),
            "llm_fallback": bool(extraction.get("fallback_reason")),
            "fallback_reason": extraction.get("fallback_reason"),
            "category": incident.category,
            "severity": incident.severity,
            "priority": {
                "score": incident.priority_score,
                "band": incident.priority_band,
                "band_label": (incident.score_breakdown or {}).get("band_label"),
            },
            "confidence": incident.confidence_detail,
            "location_precision": incident.location_precision,
        },
    }


@router.post("/alerts")
def create_alert(
    payload: AlertIngestRequest,
    session: Session = Depends(get_db),
    actor: str = Depends(get_actor),
) -> dict:
    outcome = ingest_alert(
        session,
        IngestInput(
            text=payload.text,
            source=payload.source,
            reporter=payload.reporter,
            location_text=payload.location_text,
            lat=payload.lat,
            lon=payload.lon,
            occurred_at=payload.occurred_at,
            people_hint=payload.people_hint,
            severity_hint=payload.severity_hint,
            client_ref=payload.client_ref,
            actor=actor,
            actor_kind="operator" if payload.source == "operator" else "iot",
        ),
    )
    session.commit()
    return _ingest_response(session, outcome)


_DEMO_SCENARIOS: list[dict] = [
    {
        "text": (
            "CCTV analytics detected a two-car collision blocking the eastbound lane on Meiji-dori "
            "near Shibuya Station. Airbags deployed and at least two people are being assisted at the scene."
        ),
        "source": "cctv",
        "reporter": "CCTV cam 12",
        "location_text": "Meiji-dori near Shibuya Station",
        "minutes_ago": 4,
    },
    {
        "text": (
            "Operator reports heavy smoke coming from a service tunnel at Shibuya Station. "
            "No injuries reported yet. Station staff are guiding passengers toward the Hachiko exit."
        ),
        "source": "operator",
        "reporter": "A. Tanaka",
        "location_text": "Shibuya Station",
        "minutes_ago": 2,
    },
    {
        "text": (
            "Flood sensor SH-04 reports 18 cm of standing water at the Miyashita Park underpass. "
            "The pedestrian route is impassable and water is still rising."
        ),
        "source": "sensor",
        "reporter": "Sensor SH-04",
        "location_text": "Miyashita Park",
        "minutes_ago": 6,
    },
    {
        "text": (
            "Report of a cyclist knocked down by a delivery van at the Shibuya Scramble Crossing. "
            "The cyclist is conscious but bleeding from the arm. Road is partially blocked."
        ),
        "source": "crowd",
        "reporter": "Public report",
        "location_text": "Shibuya Scramble Crossing",
        "minutes_ago": 3,
    },
]


@router.post("/demo/simulate")
def simulate_demo_alerts(
    session: Session = Depends(get_db),
    actor: str = Depends(get_actor),
) -> dict:
    settings = get_settings()
    if not settings.enable_demo_endpoints:
        raise HTTPException(status_code=404, detail="Demo endpoints are disabled")

    existing = session.scalar(select(func.count(Incident.id))) or 0
    picks = [_DEMO_SCENARIOS[(existing + offset) % len(_DEMO_SCENARIOS)] for offset in range(2)]
    now = datetime.now(timezone.utc)
    results = []
    for scenario in picks:
        outcome = ingest_alert(
            session,
            IngestInput(
                text=scenario["text"],
                source=scenario["source"],
                reporter=scenario["reporter"],
                location_text=scenario["location_text"],
                occurred_at=now - timedelta(minutes=scenario["minutes_ago"]),
                actor=actor,
                actor_kind="operator" if scenario["source"] == "operator" else "iot",
                client_ref=f"demo-{int(now.timestamp())}-{scenario['source']}",
            ),
        )
        session.commit()
        results.append(
            {
                "ref": outcome.incident.ref,
                "id": outcome.incident.id,
                "title": outcome.incident.title,
                "band": outcome.incident.priority_band,
                "score": outcome.incident.priority_score,
                "auto_linked": outcome.auto_linked,
                "duplicate_score": outcome.duplicate_score,
            }
        )
    return {"created": results, "message": f"Simulated {len(results)} IoT/operator alerts."}
