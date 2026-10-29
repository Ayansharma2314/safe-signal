"""Operator brief and checklist generation.

The brief is advisory. It never changes status, priority or assignments, and the
checklist requires explicit human approval before items can be completed.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime, timezone

from pydantic import ValidationError

from ..config import get_settings
from ..models import Incident
from ..utils import ensure_utc
from .client import chat_json
from .prompts import BRIEF_PROMPT_VERSION, BRIEF_SYSTEM, brief_user
from .schemas import LLMBrief
from ..domain.taxonomy import FLAG_LABELS, SOURCE_META, category_label


@dataclass
class BriefDraft:
    summary: str
    checklist: list[dict] = field(default_factory=list)
    uncertainties: list[str] = field(default_factory=list)
    source: str = "template"
    model: str | None = None
    error: str | None = None
    prompt_version: str = BRIEF_PROMPT_VERSION


_CHECKLISTS: dict[str, list[tuple[str, str]]] = {
    "collision": [
        ("Confirm exact location and safe access", "Verify the report against the map and nearest landmark."),
        ("Verify injury count with the reporting source", "Update the record if the number changes."),
        ("Request medical support through the normal channel if injuries are confirmed", "Human operator decides; the system does not dispatch."),
        ("Record vehicle positions, hazards and witness details", "Include fuel leaks, debris and blocked lanes."),
        ("Confirm route reopening with the on-site team", "Do not assume lanes are clear from the alert alone."),
    ],
    "fire": [
        ("Confirm fire or smoke location and wind direction", "Check nearby buildings and access routes."),
        ("Verify evacuation status with the site contact", "Record who confirmed it and when."),
        ("Request fire service through the normal channel if not already requested", "Human operator decides; the system does not dispatch."),
        ("Keep responders clear of fuel and electrical hazards", "Note any gas cylinders or overhead cables."),
        ("Record status updates from the incident commander", "Log the time of each update."),
    ],
    "medical": [
        ("Confirm patient count and consciousness", "Record only what the source can verify."),
        ("Request an ambulance through the normal channel", "Human operator decides; the system does not dispatch."),
        ("Keep the area clear for responders", "Note crowding or access constraints."),
        ("Record first-aid time and handover", "Include the receiving team if known."),
    ],
    "flood": [
        ("Confirm water depth and movement", "Do not enter moving water."),
        ("Check for trapped people or vehicles", "Escalate immediately if found."),
        ("Identify a safe detour and share it with operations", "Record which routes remain passable."),
        ("Request utilities support for the water source", "Human operator decides."),
        ("Record when water recedes and the route reopens", "Include a final safety check."),
    ],
    "infrastructure": [
        ("Confirm the affected asset and set a safe perimeter", "Photograph or reference the asset ID."),
        ("Notify the responsible maintenance team", "Record the ticket or reference number."),
        ("Record temporary signage or detour needs", "Check pedestrian access as well as vehicles."),
        ("Confirm restoration time and re-test", "Update the record with the outcome."),
    ],
    "crime": [
        ("Confirm immediate threat and exact location", "Prioritise operator safety."),
        ("Request police through the normal channel if in progress", "Human operator decides; the system does not dispatch."),
        ("Preserve the scene and avoid contact with evidence", "Note camera coverage."),
        ("Record witness details and reference numbers", "Store only what is necessary."),
    ],
    "weather": [
        ("Confirm affected routes and visibility", "Check bridges, underpasses and exposed sections."),
        ("Share a travel advisory with operations", "Use official wording; no autonomous signage changes."),
        ("Check for vulnerable people or blocked access", "Note schools and hospitals nearby."),
        ("Record when conditions improve", "Include the source of the update."),
    ],
    "hazard": [
        ("Confirm the hazard and lane affected", "Record size, movement and visibility."),
        ("Request clean-up or maintenance support", "Human operator decides."),
        ("Set temporary warning signage", "Only via authorised on-site staff."),
        ("Record when the hazard is cleared", "Include who verified it."),
    ],
    "congestion": [
        ("Confirm queue length and likely cause", "Check whether an incident upstream explains it."),
        ("Share status with transport operations", "Record the time and channel."),
        ("Identify an alternate route if delay exceeds threshold", "Do not issue navigation instructions autonomously."),
        ("Record when traffic returns to normal", "Update the incident timeline."),
    ],
    "other": [
        ("Confirm what was reported with the source", "Separate facts from assumptions."),
        ("Classify the incident with a supervisor", "Update the category if needed."),
        ("Record follow-up actions and owners", "Include times and reference numbers."),
        ("Confirm closure criteria", "State what evidence marks the incident resolved."),
    ],
}

_GENERIC_ITEM = ("Log decisions and timestamps in the incident record", "Every change is captured in the audit trail.")


def _fallback_summary(incident: Incident) -> str:
    flags = [FLAG_LABELS.get(flag, flag) for flag in (incident.flags or [])]
    parts = [f"{incident.title}."]
    if flags:
        parts.append("Reported signals: " + ", ".join(flags).lower() + ".")
    if incident.people_trapped:
        parts.append("A person is reported trapped.")
    elif incident.people_bucket and incident.people_bucket != "unknown":
        from ..domain.taxonomy import PEOPLE_BUCKETS

        parts.append(f"People affected: {PEOPLE_BUCKETS.get(incident.people_bucket, 'unknown').lower()}.")
    source = SOURCE_META.get(incident.source, {"label": incident.source})["label"]
    reported = ensure_utc(incident.reported_at).strftime("%H:%M UTC")
    parts.append(f"Reported via {source} at {reported}.")
    if incident.location_precision == "approximate":
        parts.append("Location is approximate and needs verification.")
    return " ".join(parts)


def _fallback_checklist(incident: Incident) -> list[dict]:
    items = _CHECKLISTS.get(incident.category, _CHECKLISTS["other"])
    checklist = [{"label": label, "detail": detail} for label, detail in items]
    checklist.append({"label": _GENERIC_ITEM[0], "detail": _GENERIC_ITEM[1]})
    return checklist


def _incident_facts(incident: Incident) -> dict:
    reports = [
        {
            "source": report.source,
            "received_at": ensure_utc(report.received_at).isoformat(),
            "text": report.raw_text[:600],
        }
        for report in incident.reports[:3]
    ]
    return {
        "ref": incident.ref,
        "title": incident.title,
        "category": category_label(incident.category),
        "severity": incident.severity,
        "priority": {
            "band": incident.priority_override_band or incident.priority_band,
            "score": incident.priority_score,
            "note": "Deterministic score; do not reassess." if not incident.priority_override_band else "Band was overridden by an operator; do not reassess.",
        },
        "status": incident.status,
        "location": {
            "label": incident.location_label,
            "precision": incident.location_precision,
            "coordinates": [incident.lat, incident.lon],
        },
        "people": {
            "bucket": incident.people_bucket,
            "count": incident.people_count,
            "trapped": incident.people_trapped,
            "injuries_reported": incident.injuries_reported,
        },
        "flags": [FLAG_LABELS.get(flag, flag) for flag in (incident.flags or [])],
        "hazards": incident.hazards,
        "is_ongoing": incident.is_ongoing,
        "needs_emergency_services": incident.needs_emergency_services,
        "reports": reports,
    }


def generate_brief(incident: Incident) -> BriefDraft:
    settings = get_settings()
    fallback = BriefDraft(
        summary=_fallback_summary(incident),
        checklist=_fallback_checklist(incident),
        source="template",
        uncertainties=list((incident.extraction or {}).get("uncertainties", [])),
    )

    if not settings.llm_configured:
        return fallback

    completion = chat_json(BRIEF_SYSTEM, brief_user(_incident_facts(incident)), max_tokens=900)
    if not completion.ok or completion.data is None:
        fallback.error = completion.error
        fallback.model = completion.model
        return fallback

    try:
        parsed = LLMBrief.model_validate(completion.data)
    except ValidationError as exc:
        fallback.error = f"Brief schema validation failed: {exc.errors()[:2]}"
        fallback.model = completion.model
        return fallback

    summary = parsed.summary.strip()
    if not summary:
        fallback.error = "Brief summary was empty"
        fallback.model = completion.model
        return fallback

    checklist = [
        {"label": item.label.strip()[:110], "detail": item.detail.strip()[:240]}
        for item in parsed.checklist[:8]
        if item.label.strip()
    ]
    if not checklist:
        checklist = _fallback_checklist(incident)

    return BriefDraft(
        summary=summary[:900],
        checklist=checklist,
        uncertainties=[item.strip()[:200] for item in parsed.uncertainties[:6] if item.strip()],
        source="llm",
        model=completion.model,
    )


def brief_to_json(draft: BriefDraft, *, generated_by: str) -> dict:
    return {
        "summary": draft.summary,
        "uncertainties": draft.uncertainties,
        "source": draft.source,
        "model": draft.model,
        "error": draft.error,
        "prompt_version": draft.prompt_version,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "generated_by": generated_by,
        "review_state": "draft",
        "disclaimer": "Advisory draft generated from the incident record. Not a dispatch order. Human review required.",
    }


def brief_facts_json(incident: Incident) -> str:
    return json.dumps(_incident_facts(incident), ensure_ascii=False)
