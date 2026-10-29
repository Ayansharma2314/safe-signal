"""Shared, deterministic vocabulary for SafeSignal AI.

The taxonomy is deliberately small and explicit. Everything the UI shows for
severity, status, source reliability and priority bands comes from here so the
rules and the dashboard cannot drift apart.
"""

from __future__ import annotations

from enum import StrEnum


class Category(StrEnum):
    collision = "collision"
    fire = "fire"
    medical = "medical"
    flood = "flood"
    crime = "crime"
    infrastructure = "infrastructure"
    weather = "weather"
    hazard = "hazard"
    congestion = "congestion"
    other = "other"


class Severity(StrEnum):
    S1 = "S1"
    S2 = "S2"
    S3 = "S3"
    S4 = "S4"


class Status(StrEnum):
    new = "new"
    acknowledged = "acknowledged"
    in_progress = "in_progress"
    resolved = "resolved"
    merged = "merged"


class Band(StrEnum):
    P1 = "P1"
    P2 = "P2"
    P3 = "P3"
    P4 = "P4"


class Source(StrEnum):
    operator = "operator"
    cctv = "cctv"
    sensor = "sensor"
    anpr = "anpr"
    crowd = "crowd"


CATEGORY_ORDER: list[str] = [
    Category.collision,
    Category.fire,
    Category.medical,
    Category.flood,
    Category.crime,
    Category.hazard,
    Category.infrastructure,
    Category.weather,
    Category.congestion,
    Category.other,
]

CATEGORY_META: dict[str, dict] = {
    Category.collision: {
        "label": "Vehicle collision",
        "short": "Collision",
        "baseline_severity": Severity.S3,
        "impact": 0.95,
        "icon": "car",
    },
    Category.fire: {
        "label": "Fire or smoke",
        "short": "Fire",
        "baseline_severity": Severity.S2,
        "impact": 0.95,
        "icon": "flame",
    },
    Category.medical: {
        "label": "Medical emergency",
        "short": "Medical",
        "baseline_severity": Severity.S3,
        "impact": 0.90,
        "icon": "pulse",
    },
    Category.flood: {
        "label": "Flooding or water",
        "short": "Flooding",
        "baseline_severity": Severity.S3,
        "impact": 0.78,
        "icon": "water",
    },
    Category.crime: {
        "label": "Security incident",
        "short": "Security",
        "baseline_severity": Severity.S3,
        "impact": 0.72,
        "icon": "shield",
    },
    Category.infrastructure: {
        "label": "Infrastructure fault",
        "short": "Infrastructure",
        "baseline_severity": Severity.S3,
        "impact": 0.64,
        "icon": "wrench",
    },
    Category.weather: {
        "label": "Severe weather",
        "short": "Weather",
        "baseline_severity": Severity.S3,
        "impact": 0.60,
        "icon": "storm",
    },
    Category.hazard: {
        "label": "Road hazard",
        "short": "Hazard",
        "baseline_severity": Severity.S3,
        "impact": 0.80,
        "icon": "cone",
    },
    Category.congestion: {
        "label": "Traffic disruption",
        "short": "Congestion",
        "baseline_severity": Severity.S4,
        "impact": 0.35,
        "icon": "traffic",
    },
    Category.other: {
        "label": "Unclassified incident",
        "short": "Unclassified",
        "baseline_severity": Severity.S4,
        "impact": 0.40,
        "icon": "dot",
    },
}

SEVERITY_META: dict[str, dict] = {
    Severity.S1: {"label": "Critical", "rank": 4, "color": "#ff4d5e"},
    Severity.S2: {"label": "High", "rank": 3, "color": "#ffa63d"},
    Severity.S3: {"label": "Moderate", "rank": 2, "color": "#f2d14c"},
    Severity.S4: {"label": "Low", "rank": 1, "color": "#4ecfa4"},
}

STATUS_META: dict[str, dict] = {
    Status.new: {"label": "New", "color": "#5b9dff"},
    Status.acknowledged: {"label": "Acknowledged", "color": "#ffc46b"},
    Status.in_progress: {"label": "In progress", "color": "#b28dff"},
    Status.resolved: {"label": "Resolved", "color": "#4ecfa4"},
    Status.merged: {"label": "Merged", "color": "#7d8aa0"},
}

SOURCE_META: dict[str, dict] = {
    Source.operator: {"label": "Human operator", "short": "Operator", "reliability": 0.90},
    Source.cctv: {"label": "CCTV analytics", "short": "CCTV", "reliability": 0.80},
    Source.sensor: {"label": "IoT sensor", "short": "Sensor", "reliability": 0.75},
    Source.anpr: {"label": "ANPR camera", "short": "ANPR", "reliability": 0.65},
    Source.crowd: {"label": "Crowd report", "short": "Crowd", "reliability": 0.55},
}

BAND_META: dict[str, dict] = {
    Band.P1: {"label": "Critical", "min": 80, "color": "#ff4d5e"},
    Band.P2: {"label": "High", "min": 65, "color": "#ffa63d"},
    Band.P3: {"label": "Moderate", "min": 45, "color": "#f2d14c"},
    Band.P4: {"label": "Low", "min": 0, "color": "#4ecfa4"},
}

RESOLUTION_CODES: dict[str, str] = {
    "resolved_on_scene": "Resolved on scene",
    "false_alarm": "False alarm",
    "referred": "Referred to responsible team",
    "duplicate": "Duplicate of another incident",
    "other": "Other",
}

# Flags the rule engine and the LLM are both allowed to raise. The LLM can only
# raise these exact keys; anything else is discarded before scoring.
ALLOWED_FLAGS: tuple[str, ...] = (
    "fatality",
    "trapped",
    "unconscious",
    "explosion",
    "fire",
    "injury",
    "weapon",
    "fuel_leak",
    "structural_damage",
    "overturned",
    "many_people",
    "child",
    "blocked",
    "flooding",
    "disruption",
    "minor",
)

FLAG_LABELS: dict[str, str] = {
    "fatality": "Fatality reported",
    "trapped": "Person trapped or pinned",
    "unconscious": "Person unconscious or not breathing",
    "explosion": "Explosion",
    "fire": "Fire or smoke",
    "injury": "Injuries reported",
    "weapon": "Weapon involved",
    "fuel_leak": "Fuel, gas or chemical leak",
    "structural_damage": "Structural damage or collapse",
    "overturned": "Vehicle overturned",
    "many_people": "Large group of people affected",
    "child": "Child or school involved",
    "blocked": "Route blocked",
    "flooding": "Flooding or water on route",
    "disruption": "Service or traffic disruption",
    "minor": "Minor fault",
}

FLAG_SEVERITY: dict[str, str] = {
    "fatality": Severity.S1,
    "trapped": Severity.S1,
    "unconscious": Severity.S1,
    "explosion": Severity.S1,
    "fire": Severity.S2,
    "injury": Severity.S2,
    "weapon": Severity.S2,
    "fuel_leak": Severity.S2,
    "structural_damage": Severity.S2,
    "overturned": Severity.S2,
    "many_people": Severity.S2,
    "child": Severity.S2,
    "blocked": Severity.S3,
    "flooding": Severity.S3,
    "disruption": Severity.S4,
    "minor": Severity.S4,
}

PEOPLE_BUCKETS: dict[str, str] = {
    "none": "No one affected",
    "one_to_three": "1–3 people",
    "four_to_ten": "4–10 people",
    "more_than_ten": "More than 10 people",
    "unknown": "Unknown",
}

PEOPLE_RAW: dict[str, float] = {
    "none": 0.0,
    "one_to_three": 0.5,
    "four_to_ten": 0.8,
    "more_than_ten": 1.0,
    "unknown": 0.3,
}


def severity_rank(severity: str) -> int:
    return SEVERITY_META.get(severity, SEVERITY_META[Severity.S3])["rank"]


def worst_severity(*severities: str | None) -> str:
    best = Severity.S4
    for candidate in severities:
        if candidate and severity_rank(candidate) > severity_rank(best):
            best = candidate  # type: ignore[assignment]
    return best


def band_for_score(score: int | float) -> str:
    if score >= BAND_META[Band.P1]["min"]:
        return Band.P1
    if score >= BAND_META[Band.P2]["min"]:
        return Band.P2
    if score >= BAND_META[Band.P3]["min"]:
        return Band.P3
    return Band.P4


def band_rank(band: str | None) -> int:
    return {"P1": 4, "P2": 3, "P3": 2, "P4": 1}.get(band or "", 0)


def category_label(category: str, short: bool = False) -> str:
    meta = CATEGORY_META.get(category, CATEGORY_META[Category.other])
    return meta["short"] if short else meta["label"]
