"""Deterministic, explainable incident priority scoring."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from app.domain import (
    LOCATION_BY_NAME,
    PRIORITY_BANDS,
    PRIORITY_LABELS,
    SEVERITY_LABELS,
    SEVERITY_POINTS,
    EventType,
)

IMPACT_BANDS = (
    (0, 0, "No people count provided."),
    (1, 2, "A small number of people may be affected (1–2)."),
    (3, 10, "A moderate group may be affected (3–10)."),
    (11, 50, "A large group may be affected (11–50)."),
)
IMPACT_POINTS = (0, 8, 15, 21, 25)
HAZARD_POINTS = {0: 0, 1: 10, 2: 15, 3: 18}
HAZARD_MAX = 20

EXPOSURE_WEIGHTS = {
    "major transit hub": 15,
    "healthcare facility": 15,
    "school zone": 15,
    "public gathering area": 10,
    "pedestrian area": 10,
    "high-occupancy building": 10,
    "vehicle and pedestrian interface": 5,
    "service access route": 5,
    "parking structure": 5,
    "industrial service area": 5,
}


@dataclass(frozen=True)
class PriorityResult:
    score: int
    level: str
    label: str
    factors: list[dict[str, Any]]


def priority_level(score: int) -> str:
    for band in PRIORITY_BANDS:
        if band["min_score"] <= score <= band["max_score"]:
            return str(band["level"])
    return "P4"


def impact_points(people_affected: int) -> tuple[int, str]:
    if people_affected <= 0:
        return 0, "No people count provided in the source report."
    if people_affected <= 2:
        return 8, f"{people_affected} people noted in the source report (1–2 band)."
    if people_affected <= 10:
        return 15, f"{people_affected} people noted in the source report (3–10 band)."
    if people_affected <= 50:
        return 21, f"{people_affected} people noted in the source report (11–50 band)."
    return 25, f"{people_affected} people noted in the source report (more than 50)."


def hazard_points(hazards: list[str]) -> tuple[int, str]:
    if not hazards:
        return 0, "No specific hazard signals detected."
    points = HAZARD_POINTS.get(len(hazards), HAZARD_MAX)
    return points, "Signals: " + ", ".join(hazards) + "."


def exposure_points(location_name: str | None, event_type: str) -> tuple[int, str, list[str]]:
    if not location_name:
        return 0, "No resolved location, so no location-exposure points applied.", []
    location = LOCATION_BY_NAME.get(location_name)
    if not location:
        return 0, "Location is not in the exposure gazetteer; operator review required.", []
    tags = list(location.exposure_tags)
    points = max((EXPOSURE_WEIGHTS.get(tag, 0) for tag in tags), default=0)
    if points == 0 and event_type in {EventType.TRANSIT_DISRUPTION.value, EventType.PUBLIC_SAFETY.value}:
        points = 5
        tags.append("transport / public-realm interface")
    explanation = f"Exposure flags: {', '.join(tags)}." if tags else "No high-exposure location flags identified."
    return min(points, 15), explanation, tags


def calculate_priority(
    severity: str,
    people_affected: int,
    hazards: list[str],
    location_name: str | None,
    event_type: str,
) -> PriorityResult:
    """Return a 0–100 score built from four separately reviewable factors.

    The score is intentionally a plain sum. No opaque model output, randomness,
    or external service is involved.
    """
    severity_points = SEVERITY_POINTS.get(severity, SEVERITY_POINTS["unknown"])
    severity_explanation = f"{SEVERITY_LABELS.get(severity, 'Unclassified')} severity from deterministic safety signals."
    impact, impact_explanation = impact_points(max(0, people_affected))
    hazards_pts, hazard_explanation = hazard_points(hazards)
    exposure, exposure_explanation, exposure_tags = exposure_points(location_name, event_type)

    factors: list[dict[str, Any]] = [
        {
            "key": "severity",
            "label": "Severity base",
            "points": severity_points,
            "max_points": 40,
            "explanation": severity_explanation,
        },
        {
            "key": "impact",
            "label": "People affected",
            "points": impact,
            "max_points": 25,
            "explanation": impact_explanation,
        },
        {
            "key": "hazards",
            "label": "Hazard load",
            "points": hazards_pts,
            "max_points": 20,
            "explanation": hazard_explanation,
            "items": hazards,
        },
        {
            "key": "exposure",
            "label": "Location exposure",
            "points": exposure,
            "max_points": 15,
            "explanation": exposure_explanation,
            "items": exposure_tags,
        },
    ]
    score = min(100, max(0, sum(int(factor["points"]) for factor in factors)))
    level = priority_level(score)
    return PriorityResult(
        score=score,
        level=level,
        label=PRIORITY_LABELS[level],
        factors=factors,
    )
