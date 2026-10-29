"""Alert ingestion pipeline.

alert text → extraction → geocoding → deterministic severity/priority →
duplicate check → incident record + audit trail.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..models import DuplicateLink, Incident, Report, utcnow
from .audit import add_event
from .dedupe import DuplicateCandidate, find_duplicate_candidates
from .extraction import Extraction, bucket_for_count, run_extraction
from .geo import get_district, resolve_location
from .prioritization import compute_confidence, compute_priority, decide_severity
from .taxonomy import (
    BAND_META,
    PEOPLE_BUCKETS,
    PEOPLE_RAW,
    SOURCE_META,
    Severity,
    Source,
    Status,
    band_for_score,
    category_label,
    severity_rank,
    worst_severity,
)

_URGENCY_IN_TITLE = re.compile(
    r"\b(?:p[1-4]|priority|priority[- ]?one|critical|urgent|high[- ]priority|emergency level)\b",
    re.IGNORECASE,
)


@dataclass
class IngestInput:
    text: str
    source: str = Source.operator
    reporter: str | None = None
    location_text: str | None = None
    lat: float | None = None
    lon: float | None = None
    occurred_at: datetime | None = None
    people_hint: int | None = None
    severity_hint: str | None = None
    client_ref: str | None = None
    actor: str = "Operator"
    actor_kind: str = "operator"


@dataclass
class IngestOutcome:
    incident: Incident
    created: bool
    auto_linked: bool = False
    idempotent_replay: bool = False
    duplicate_score: float | None = None
    duplicate_reasons: list[str] = field(default_factory=list)
    extraction: dict = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)


def recompute_incident(incident: Incident, *, report_count: int | None = None) -> None:
    """Recompute deterministic priority and confidence from stored fields."""
    extraction = incident.extraction or {}
    count = report_count if report_count is not None else incident.corroboration_count
    incident.corroboration_count = max(1, count)

    priority = compute_priority(
        severity=incident.severity,
        category=incident.category,
        people_bucket=incident.people_bucket,
        people_trapped=incident.people_trapped,
        location_sensitivity=incident.location_sensitivity,
        corroboration_count=incident.corroboration_count,
        source=incident.source,
        location_label=incident.location_label,
    )
    incident.priority_score = priority["score"]
    incident.priority_band = priority["band"]
    incident.score_breakdown = priority

    confidence = compute_confidence(
        category_confidence=float(extraction.get("category_confidence", 0.5)),
        severity_from_signal=bool(extraction.get("flags")),
        severity_from_operator=bool(extraction.get("severity_from_operator")),
        people_explicit=bool(extraction.get("people_explicit") or incident.people_trapped),
        location_confidence=float(extraction.get("location_confidence", 0.4)),
        occurrence_time_known=incident.occurred_at is not None,
        report_count=incident.corroboration_count,
    )
    incident.confidence = round(confidence["score"] / 100, 3)
    incident.confidence_detail = confidence
    incident.updated_at = utcnow()


def _sanitize_title(candidate: str | None, fallback: str) -> str:
    if not candidate:
        return fallback
    cleaned = re.sub(r"\s+", " ", candidate).strip()
    if not cleaned or _URGENCY_IN_TITLE.search(cleaned):
        return fallback
    return cleaned[:150]


def _fallback_title(category: str, location_label: str, precision: str) -> str:
    district = get_district()
    prefix = category_label(category)
    if precision == "approximate":
        return f"{prefix} reported in {district.short_name}"
    if location_label.startswith(("Near ", "Within ")):
        return f"{prefix} at {location_label}"
    return f"{prefix} near {location_label}"


def _people_bucket_max(left: str, right: str) -> str:
    return left if PEOPLE_RAW.get(left, 0) >= PEOPLE_RAW.get(right, 0) else right


def _attach_report(
    session: Session,
    incident: Incident,
    data: IngestInput,
    extraction: Extraction,
    *,
    location_label: str,
    location_precision: str,
    location_confidence: float,
) -> Report:
    report = Report(
        incident_id=incident.id,
        raw_text=data.text.strip(),
        source=data.source,
        reporter=data.reporter,
        received_at=utcnow(),
        extraction_method=extraction.method,
        confidence=extraction.category_confidence,
        client_ref=data.client_ref,
        details={
            "location_label": location_label,
            "location_precision": location_precision,
            "location_confidence": location_confidence,
            "extraction_method": extraction.method,
            "model": extraction.model,
            "signals": [signal.to_dict() for signal in extraction.flags],
            "uncertainties": list(extraction.uncertainties),
        },
    )
    session.add(report)
    return report


def _merge_corroborating_facts(incident: Incident, extraction: Extraction, severity: str) -> None:
    incident.severity = worst_severity(incident.severity, severity)
    incident.people_bucket = _people_bucket_max(incident.people_bucket, extraction.people_bucket)
    incident.people_trapped = incident.people_trapped or extraction.trapped
    incident.injuries_reported = incident.injuries_reported or extraction.injuries_reported
    incident.is_ongoing = incident.is_ongoing or extraction.is_ongoing
    incident.needs_emergency_services = incident.needs_emergency_services or extraction.needs_emergency_services
    incident.hazards = sorted({*(incident.hazards or []), *extraction.hazards})
    incident.flags = sorted({*(incident.flags or []), *extraction.flag_keys()})
    if incident.people_count is None and extraction.people_count is not None:
        incident.people_count = extraction.people_count


def _duplicate_link(
    session: Session,
    incident: Incident,
    candidate: DuplicateCandidate,
    *,
    actor: str,
) -> DuplicateLink:
    link = DuplicateLink(
        incident_id=incident.id,
        candidate_id=candidate.incident.id,
        score=candidate.score,
        reasons=list(candidate.reasons),
        status="suggested",
    )
    session.add(link)
    add_event(
        session,
        incident,
        "duplicate.suggested",
        f"Possible duplicate of {candidate.incident.ref} ({candidate.score * 100:.0f}% match) — awaiting operator review.",
        actor="duplicate engine",
        detail={
            "candidate_ref": candidate.incident.ref,
            "candidate_id": candidate.incident.id,
            "score": candidate.score,
            "distance_m": candidate.distance_m,
            "minutes_apart": candidate.minutes_apart,
            "text_similarity": candidate.text_similarity,
            "reasons": list(candidate.reasons),
        },
    )
    add_event(
        session,
        candidate.incident,
        "duplicate.candidate",
        f"New alert {incident.ref} may describe the same event ({candidate.score * 100:.0f}% match).",
        actor="duplicate engine",
        detail={"candidate_ref": incident.ref, "candidate_id": incident.id, "score": candidate.score},
    )
    return link


def ingest_alert(session: Session, data: IngestInput) -> IngestOutcome:
    settings = get_settings()

    if data.client_ref:
        existing = session.scalar(
            select(Report).where(Report.source == data.source, Report.client_ref == data.client_ref)
        )
        if existing:
            incident = session.get(Incident, existing.incident_id)
            return IngestOutcome(
                incident=incident,  # type: ignore[arg-type]
                created=False,
                auto_linked=incident is not None and incident.corroboration_count > 1,
                idempotent_replay=True,
                warnings=["Duplicate IoT delivery ignored (client_ref already processed)."],
            )

    now = datetime.now(timezone.utc)
    extraction = run_extraction(data.text, now=now)

    if data.people_hint is not None:
        extraction.people_count = data.people_hint
        extraction.people_bucket = bucket_for_count(data.people_hint)
        extraction.people_explicit = True
    if data.occurred_at is not None:
        extraction.occurred_at = data.occurred_at

    severity, severity_notes = decide_severity(extraction.category, extraction.flag_keys(), data.severity_hint)

    location_input = data.location_text or extraction.location_text or data.text
    location = resolve_location(location_input, data.lat, data.lon)
    fallback_title = _fallback_title(extraction.category, location.label, location.precision)
    title = _sanitize_title(extraction.title, fallback_title)

    candidates = find_duplicate_candidates(
        session,
        text=data.text,
        category=extraction.category,
        lat=location.lat,
        lon=location.lon,
        occurred_at=extraction.occurred_at or now,
    )
    best = candidates[0] if candidates else None

    extraction_payload = extraction.to_audit_dict()
    extraction_payload.update(
        {
            "severity_notes": severity_notes,
            "severity_from_operator": bool(data.severity_hint),
            "location_confidence": location.confidence,
            "location_precision": location.precision,
            "location_notes": list(location.notes),
        }
    )

    warnings: list[str] = []
    if extraction.fallback_reason:
        warnings.append("LLM extraction was unavailable; deterministic rules were used.")
    if location.confidence < 0.5:
        warnings.append("Location is approximate and should be confirmed by the operator.")
    if extraction.uncertainties:
        warnings.append(f"{len(extraction.uncertainties)} extraction uncertaint{'y' if len(extraction.uncertainties) == 1 else 'ies'} recorded.")

    auto_merge = (
        best is not None
        and best.score >= settings.dedupe_auto_merge_threshold
        and best.text_similarity >= settings.dedupe_min_text_similarity_for_merge
    )

    if best is not None and auto_merge:
        incident = best.incident
        _attach_report(
            session,
            incident,
            data,
            extraction,
            location_label=location.label,
            location_precision=location.precision,
            location_confidence=location.confidence,
        )
        _merge_corroborating_facts(incident, extraction, severity)
        session.flush()
        count = session.scalar(select(func.count(Report.id)).where(Report.incident_id == incident.id)) or 1
        recompute_incident(incident, report_count=int(count))
        add_event(
            session,
            incident,
            "report.linked",
            f"Corroborating report linked automatically from {SOURCE_META.get(data.source, {'label': data.source})['label']} ({best.score * 100:.0f}% match).",
            actor="duplicate engine",
            detail={
                "score": best.score,
                "distance_m": best.distance_m,
                "minutes_apart": best.minutes_apart,
                "text_similarity": best.text_similarity,
                "reasons": list(best.reasons),
                "severity": severity,
                "report_text": data.text[:400],
            },
        )
        return IngestOutcome(
            incident=incident,
            created=False,
            auto_linked=True,
            duplicate_score=best.score,
            duplicate_reasons=list(best.reasons),
            extraction=extraction_payload,
            warnings=warnings,
        )

    incident = Incident(
        ref="",
        title=title,
        summary=extraction.summary,
        category=extraction.category,
        severity=severity,
        status=Status.new,
        mode=extraction.mode,
        lat=location.lat,
        lon=location.lon,
        location_text=location.text or location.label,
        location_label=location.label,
        location_precision=location.precision,
        location_sensitivity=location.sensitivity,
        people_count=extraction.people_count,
        people_bucket=extraction.people_bucket,
        people_trapped=extraction.trapped,
        injuries_reported=extraction.injuries_reported,
        is_ongoing=extraction.is_ongoing,
        needs_emergency_services=extraction.needs_emergency_services,
        source=data.source,
        source_reliability=SOURCE_META.get(data.source, {"reliability": 0.55})["reliability"],
        hazards=extraction.hazards,
        flags=extraction.flag_keys(),
        extraction=extraction_payload,
        ai_brief={},
        corroboration_count=1,
        reported_at=now,
        occurred_at=extraction.occurred_at,
        created_at=now,
        updated_at=now,
    )
    session.add(incident)
    session.flush()
    incident.ref = f"SS-{now.year}-{incident.id:04d}"

    report = _attach_report(
        session,
        incident,
        data,
        extraction,
        location_label=location.label,
        location_precision=location.precision,
        location_confidence=location.confidence,
    )
    report.confidence = round(
        compute_confidence(
            category_confidence=extraction.category_confidence,
            severity_from_signal=bool(extraction.flags),
            severity_from_operator=bool(data.severity_hint),
            people_explicit=extraction.people_explicit or extraction.trapped,
            location_confidence=location.confidence,
            occurrence_time_known=extraction.occurred_at is not None,
            report_count=1,
        )["score"]
        / 100,
        3,
    )

    recompute_incident(incident, report_count=1)

    source_meta = SOURCE_META.get(data.source, {"label": data.source, "short": data.source})
    add_event(
        session,
        incident,
        "alert.received",
        f"Alert received from {source_meta['label']}"
        + (f" ({data.reporter})." if data.reporter else "."),
        actor=data.reporter or source_meta["label"],
        actor_kind=data.actor_kind,
        detail={
            "source": data.source,
            "reporter": data.reporter,
            "client_ref": data.client_ref,
            "raw_text": data.text[:1000],
        },
    )

    flag_summary = ", ".join(extraction.flag_keys()) or "no safety signals"
    add_event(
        session,
        incident,
        "triage.completed",
        f"Extracted as {category_label(extraction.category).lower()} · severity {severity} · priority {incident.priority_band} ({incident.priority_score}/100). Signals: {flag_summary}.",
        actor="triage engine",
        detail={
            "extraction": extraction_payload,
            "severity": severity,
            "severity_notes": severity_notes,
            "band": incident.priority_band,
            "score": incident.priority_score,
            "confidence": incident.confidence,
            "location": {
                "label": location.label,
                "lat": location.lat,
                "lon": location.lon,
                "precision": location.precision,
                "confidence": location.confidence,
                "notes": list(location.notes),
            },
            "duplicate_candidates": [
                {"ref": candidate.incident.ref, "score": candidate.score} for candidate in candidates[:5]
            ],
        },
    )

    if extraction.fallback_reason:
        add_event(
            session,
            incident,
            "extraction.fallback",
            "Configured LLM was unavailable; rule-based extraction was used instead.",
            actor="triage engine",
            detail={"reason": extraction.fallback_reason},
        )

    if best is not None:
        _duplicate_link(session, incident, best, actor=data.actor)
        warnings.append(
            f"Possible duplicate of {best.incident.ref} ({best.score * 100:.0f}% match) — review required."
        )

    session.flush()
    return IngestOutcome(
        incident=incident,
        created=True,
        auto_linked=False,
        duplicate_score=best.score if best else None,
        duplicate_reasons=list(best.reasons) if best else [],
        extraction=extraction_payload,
        warnings=warnings,
    )


def effective_band(incident: Incident) -> str:
    if incident.priority_override_band:
        return incident.priority_override_band
    return incident.priority_band or band_for_score(incident.priority_score)


def band_label(band: str) -> str:
    return BAND_META.get(band, {"label": band})["label"]


def people_label(bucket: str) -> str:
    return PEOPLE_BUCKETS.get(bucket, "Unknown")


def severity_is_critical(severity: str) -> bool:
    return severity_rank(severity) >= severity_rank(Severity.S1)
