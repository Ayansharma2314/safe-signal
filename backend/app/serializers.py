from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from .domain.taxonomy import (
    BAND_META,
    CATEGORY_META,
    FLAG_LABELS,
    PEOPLE_BUCKETS,
    RESOLUTION_CODES,
    SEVERITY_META,
    SOURCE_META,
    STATUS_META,
    Band,
    Severity,
    Status,
    band_rank,
    category_label,
)
from .models import ChecklistItem, DuplicateLink, Incident, IncidentEvent, Report


def iso(value: datetime | None) -> str | None:
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def effective_band(incident: Incident) -> str:
    return incident.priority_override_band or incident.priority_band or Band.P4


def _flag_payload(incident: Incident, *, detail: bool) -> list[dict]:
    extraction = incident.extraction or {}
    signals = extraction.get("flags") or []
    evidence = {
        signal.get("flag"): {"evidence": signal.get("evidence", ""), "source": signal.get("source", "rules")}
        for signal in signals
        if isinstance(signal, dict)
    }
    payload = []
    for flag in incident.flags or []:
        entry = {
            "key": flag,
            "label": FLAG_LABELS.get(flag, flag),
        }
        if detail:
            entry.update(evidence.get(flag, {"evidence": "", "source": "rules"}))
        payload.append(entry)
    return payload


def serialize_report(report: Report) -> dict:
    meta = SOURCE_META.get(report.source, {"label": report.source, "short": report.source, "reliability": 0.5})
    return {
        "id": report.id,
        "raw_text": report.raw_text,
        "source": report.source,
        "source_label": meta["label"],
        "source_short": meta.get("short", report.source),
        "reporter": report.reporter,
        "received_at": iso(report.received_at),
        "extraction_method": report.extraction_method,
        "confidence": round(report.confidence * 100),
        "client_ref": report.client_ref,
        "details": report.details or {},
    }


def serialize_checklist_item(item: ChecklistItem) -> dict:
    return {
        "id": item.id,
        "label": item.label,
        "detail": item.detail,
        "status": item.status,
        "source": item.source,
        "position": item.position,
        "completed_at": iso(item.completed_at),
    }


def serialize_event(event: IncidentEvent) -> dict:
    return {
        "id": event.id,
        "action": event.action,
        "message": event.message,
        "actor": event.actor,
        "actor_kind": event.actor_kind,
        "detail": event.detail or {},
        "created_at": iso(event.created_at),
    }


def serialize_incident_ref(incident: Incident) -> dict:
    return {
        "id": incident.id,
        "ref": incident.ref,
        "title": incident.title,
        "status": incident.status,
        "status_label": STATUS_META.get(incident.status, {}).get("label", incident.status),
        "severity": incident.severity,
        "band": effective_band(incident),
        "band_label": BAND_META.get(effective_band(incident), {}).get("label", ""),
        "category": incident.category,
        "category_label": category_label(incident.category),
        "location_label": incident.location_label,
        "created_at": iso(incident.created_at),
    }


def serialize_link(link: DuplicateLink, perspective_id: int) -> dict:
    outgoing = link.incident_id == perspective_id
    other = link.candidate if outgoing else link.incident
    return {
        "id": link.id,
        "direction": "outgoing" if outgoing else "incoming",
        "score": link.score,
        "score_percent": round(link.score * 100),
        "reasons": link.reasons or [],
        "status": link.status,
        "created_at": iso(link.created_at),
        "decided_by": link.decided_by,
        "decided_at": iso(link.decided_at),
        "other": serialize_incident_ref(other) if other is not None else None,
    }


def _duplicate_count(session: Session, incident: Incident) -> int:
    return int(
        session.scalar(
            select(func.count(DuplicateLink.id)).where(
                DuplicateLink.status == "suggested",
                or_(DuplicateLink.incident_id == incident.id, DuplicateLink.candidate_id == incident.id),
            )
        )
        or 0
    )


def serialize_incident(session: Session, incident: Incident, *, detail: bool = False) -> dict:
    extraction = incident.extraction or {}
    band = effective_band(incident)
    confidence_detail = incident.confidence_detail or {}
    score_breakdown = incident.score_breakdown or {}
    source_meta = SOURCE_META.get(incident.source, {"label": incident.source, "short": incident.source, "reliability": 0.5})

    merged_into = None
    if incident.merged_into_id:
        target = session.get(Incident, incident.merged_into_id)
        if target:
            merged_into = {"id": target.id, "ref": target.ref, "title": target.title}

    payload: dict[str, Any] = {
        "id": incident.id,
        "ref": incident.ref,
        "title": incident.title,
        "summary": incident.summary,
        "category": incident.category,
        "category_label": category_label(incident.category),
        "category_short": CATEGORY_META.get(incident.category, CATEGORY_META["other"])["short"],
        "severity": incident.severity,
        "severity_label": SEVERITY_META.get(incident.severity, {}).get("label", incident.severity),
        "status": incident.status,
        "status_label": STATUS_META.get(incident.status, {}).get("label", incident.status),
        "mode": incident.mode,
        "priority": {
            "score": incident.priority_score,
            "band": incident.priority_band,
            "band_label": BAND_META.get(incident.priority_band, {}).get("label", ""),
            "effective_band": band,
            "effective_band_label": BAND_META.get(band, {}).get("label", ""),
            "overridden": bool(incident.priority_override_band),
            "override_band": incident.priority_override_band,
            "override_reason": incident.priority_override_reason,
            "override_by": incident.priority_override_by,
            "override_at": iso(incident.priority_override_at),
            "model_version": score_breakdown.get("model_version"),
        },
        "confidence": {
            "score": round(incident.confidence * 100),
            "label": confidence_detail.get("label", "moderate"),
            "low_confidence_fields": confidence_detail.get("low_confidence_fields", []),
        },
        "location": {
            "text": incident.location_text,
            "label": incident.location_label,
            "lat": incident.lat,
            "lon": incident.lon,
            "precision": incident.location_precision,
            "sensitivity": incident.location_sensitivity,
            "confidence": round(float(extraction.get("location_confidence", 0.4)) * 100),
            "notes": extraction.get("location_notes", []),
        },
        "people": {
            "bucket": incident.people_bucket,
            "label": PEOPLE_BUCKETS.get(incident.people_bucket, "Unknown"),
            "count": incident.people_count,
            "trapped": incident.people_trapped,
            "injuries_reported": incident.injuries_reported,
        },
        "source": {
            "key": incident.source,
            **source_meta,
        },
        "corroboration_count": incident.corroboration_count,
        "report_count": len(incident.reports) if detail else incident.corroboration_count,
        "flags": _flag_payload(incident, detail=detail),
        "hazards": incident.hazards or [],
        "is_ongoing": incident.is_ongoing,
        "needs_emergency_services": incident.needs_emergency_services,
        "has_brief": bool(incident.ai_brief),
        "duplicate_suggestions": _duplicate_count(session, incident),
        "created_at": iso(incident.created_at),
        "updated_at": iso(incident.updated_at),
        "reported_at": iso(incident.reported_at),
        "occurred_at": iso(incident.occurred_at),
        "resolved_at": iso(incident.resolved_at),
        "resolution": (
            {
                "code": incident.resolution_code,
                "label": RESOLUTION_CODES.get(incident.resolution_code or "", None),
                "note": incident.resolution_note,
            }
            if incident.resolution_code
            else None
        ),
        "merged_into": merged_into,
        "detail_loaded": detail,
    }

    if detail:
        link_stmt = (
            select(DuplicateLink)
            .where(or_(DuplicateLink.incident_id == incident.id, DuplicateLink.candidate_id == incident.id))
            .order_by(DuplicateLink.created_at.desc())
        )
        links = [serialize_link(link, incident.id) for link in session.scalars(link_stmt)]
        events = list(
            session.scalars(
                select(IncidentEvent)
                .where(IncidentEvent.incident_id == incident.id)
                .order_by(IncidentEvent.created_at.desc(), IncidentEvent.id.desc())
                .limit(60)
            )
        )
        payload.update(
            {
                "score_breakdown": score_breakdown,
                "confidence_detail": confidence_detail,
                "reports": [serialize_report(report) for report in incident.reports],
                "checklist": [serialize_checklist_item(item) for item in incident.checklist],
                "duplicate_links": [link for link in links if link["direction"] == "outgoing"],
                "incoming_duplicates": [link for link in links if link["direction"] == "incoming"],
                "ai_brief": incident.ai_brief or None,
                "extraction": {
                    "method": extraction.get("method", "rules"),
                    "model": extraction.get("model"),
                    "latency_ms": extraction.get("latency_ms"),
                    "fallback_reason": extraction.get("fallback_reason"),
                    "category_source": extraction.get("category_source", "rules"),
                    "severity_notes": extraction.get("severity_notes", []),
                    "uncertainties": extraction.get("uncertainties", []),
                    "ignored_fields": extraction.get("ignored_fields", []),
                    "location_notes": extraction.get("location_notes", []),
                    "signal_details": extraction.get("flags", []),
                },
                "audit": [serialize_event(event) for event in events],
            }
        )

    return payload


def sort_incidents(incidents: list[Incident]) -> list[Incident]:
    return sorted(
        incidents,
        key=lambda incident: (
            band_rank(effective_band(incident)),
            incident.priority_score,
            incident.created_at,
        ),
        reverse=True,
    )


def map_point(session: Session, incident: Incident) -> dict:
    band = effective_band(incident)
    return {
        "id": incident.id,
        "ref": incident.ref,
        "title": incident.title,
        "category": incident.category,
        "category_label": category_label(incident.category),
        "severity": incident.severity,
        "status": incident.status,
        "band": band,
        "band_label": BAND_META.get(band, {}).get("label", ""),
        "score": incident.priority_score,
        "lat": incident.lat,
        "lon": incident.lon,
        "location_label": incident.location_label,
        "location_precision": incident.location_precision,
        "people_bucket": incident.people_bucket,
        "duplicate_suggestions": _duplicate_count(session, incident),
        "is_ongoing": incident.is_ongoing,
        "created_at": iso(incident.created_at),
    }
