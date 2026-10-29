"""Deterministic extraction, validation, and safety-signal scanning.

The external LLM may propose a classification, summary, and checklist. Facts that
influence the priority score (hazards, people affected, severity) are independently
scanned from the source text by deterministic rules in this module. LLM-supplied
hazards are accepted only when the same evidence is present in the source text.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from app.domain import (
    DEMO_LOCATIONS,
    EVENT_TYPE_LABELS,
    EventType,
    LOCATION_BY_NAME,
    Severity,
    truncate,
)
from app.utils import normalize_ws


@dataclass(frozen=True)
class HazardRule:
    label: str
    pattern: re.Pattern[str]


HAZARD_RULES: tuple[HazardRule, ...] = (
    HazardRule("Fire", re.compile(r"\b(?:fire|fires|flames?|burning)\b", re.I)),
    HazardRule("Smoke", re.compile(r"\b(?:smoke|smoky)\b", re.I)),
    HazardRule("Explosion risk", re.compile(r"\b(?:explosion|explosive|gas leak|gas smell)\b", re.I)),
    HazardRule(
        "Fuel or chemical spill",
        re.compile(r"\b(?:fuel spill|diesel spill|oil spill|chemical spill|hazmat|leaking fuel)\b", re.I),
    ),
    HazardRule(
        "Live electrical hazard",
        re.compile(
            r"\b(?:live wire|downed (?:power )?line|power line down|exposed wiring|electrical hazard)\b",
            re.I,
        ),
    ),
    HazardRule(
        "Floodwater",
        re.compile(r"\b(?:flood(?:ing|ed)?|knee-deep|standing water|storm drain overflow(?:ing)?)\b", re.I),
    ),
    HazardRule(
        "Blocked access",
        re.compile(
            r"\b(?:blocked|blocking|obstruct(?:ed|ion)?|debris|fallen tree|fallen sign|stalled vehicle)\b",
            re.I,
        ),
    ),
    HazardRule(
        "Reported injuries",
        re.compile(r"\b(?:injur(?:y|ies|ed)|bleeding|fracture(?:d)?|wounded|cut on)\b", re.I),
    ),
    HazardRule("Trapped person", re.compile(r"\b(?:trapped|pinned|entrapment)\b", re.I)),
    HazardRule("Weapon reported", re.compile(r"\b(?:weapon|knife|firearm|gun)\b", re.I)),
    HazardRule(
        "Crowd safety risk",
        re.compile(r"\b(?:crowd surge|stampede|crushing|crowd crush)\b", re.I),
    ),
    HazardRule(
        "Structural damage",
        re.compile(r"\b(?:building collapse|collapsed|structural damage|unsafe structure)\b", re.I),
    ),
    HazardRule(
        "Suspicious item",
        re.compile(r"\b(?:suspicious package|suspicious bag|unattended bag|unattended package)\b", re.I),
    ),
)

ALLOWED_HAZARDS = tuple(rule.label for rule in HAZARD_RULES)
HAZARD_ALIASES = {
    "fire": "Fire",
    "smoke": "Smoke",
    "explosion": "Explosion risk",
    "gas leak": "Explosion risk",
    "fuel spill": "Fuel or chemical spill",
    "chemical spill": "Fuel or chemical spill",
    "live wires": "Live electrical hazard",
    "downed power line": "Live electrical hazard",
    "flooding": "Floodwater",
    "flood": "Floodwater",
    "blocked road": "Blocked access",
    "debris": "Blocked access",
    "injuries": "Reported injuries",
    "injury": "Reported injuries",
    "trapped person": "Trapped person",
    "weapon": "Weapon reported",
    "crowd": "Crowd safety risk",
    "structural damage": "Structural damage",
    "suspicious package": "Suspicious item",
}

EVENT_RULES: tuple[tuple[EventType, re.Pattern[str]], ...] = (
    (
        EventType.FIRE,
        re.compile(r"\b(?:fire|smoke|smoky|flames?|burning|burning smell)\b", re.I),
    ),
    (
        EventType.PUBLIC_SAFETY,
        re.compile(
            r"\b(?:weapon|knife|gun|fight|assault|suspicious (?:package|bag)|unattended (?:bag|package)|"
            r"stampede|crush|riot|crowd surge)\b",
            re.I,
        ),
    ),
    (
        EventType.MEDICAL,
        re.compile(
            r"\b(?:medical|unconscious|not breathing|breathing difficulty|cardiac|seizure|faint|"
            r"collapsed person|chest pain|overdose)\b",
            re.I,
        ),
    ),
    (
        EventType.ROAD_COLLISION,
        re.compile(
            r"\b(?:collision|crash|rear-end(?:ed)?|two-car|multi-vehicle|airbags?|vehicle impact|"
            r"hit by (?:a )?(?:car|truck|vehicle)|fender bender)\b",
            re.I,
        ),
    ),
    (
        EventType.PEDESTRIAN_INCIDENT,
        re.compile(r"\b(?:pedestrian|cyclist|bike lane|crosswalk|hit-and-run|struck on foot)\b", re.I),
    ),
    (
        EventType.FLOODING,
        re.compile(r"\b(?:flood(?:ing|ed)?|storm drain|standing water|water main break)\b", re.I),
    ),
    (
        EventType.INFRASTRUCTURE_HAZARD,
        re.compile(
            r"\b(?:live wire|downed (?:power )?line|gas leak|power outage|structural damage|sinkhole|"
            r"exposed wiring|electrical hazard|unsafe structure)\b",
            re.I,
        ),
    ),
    (
        EventType.TRANSIT_DISRUPTION,
        re.compile(
            r"\b(?:transit disruption|train (?:delay|stopped)|bus (?:delay|detour)|platform closed|"
            r"service suspended|shuttle replacement)\b",
            re.I,
        ),
    ),
    (
        EventType.OBSTRUCTION,
        re.compile(
            r"\b(?:blocked|blocking|obstruction|obstructed|debris|fallen tree|fallen sign|stalled vehicle|"
            r"stalled van)\b",
            re.I,
        ),
    ),
)

CRITICAL_TEXT = re.compile(
    r"\b(?:mass casualty|multiple casualties|explosion|trapped|pinned|unconscious|not breathing|"
    r"cardiac arrest|building collapse|structural collapse|active weapon|armed person|gas leak|"
    r"major fire|serious bleeding)\b",
    re.I,
)
MINOR_TEXT = re.compile(
    r"\b(?:minor|no injuries|no one (?:was )?(?:hurt|injured)|nobody (?:was )?(?:hurt|injured)|"
    r"without injury|cordoned off|cosmetic damage|small spill)\b",
    re.I,
)
HIGH_HAZARDS = {
    "Fire",
    "Explosion risk",
    "Reported injuries",
    "Trapped person",
    "Weapon reported",
    "Structural damage",
    "Live electrical hazard",
}
NO_HAZARD_PREFIX = re.compile(
    r"\b(?:no|not|without|none|zero|absence of|free of|cleared)\b(?:\W+\w+){0,3}\W*$",
    re.I,
)

NUMBER_WORDS = {
    "one": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "six": 6,
    "seven": 7,
    "eight": 8,
    "nine": 9,
    "ten": 10,
    "eleven": 11,
    "twelve": 12,
    "thirteen": 13,
    "fourteen": 14,
    "fifteen": 15,
    "twenty": 20,
    "thirty": 30,
    "fifty": 50,
}

NUMBER_TOKEN = r"(?:\d{1,4}|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|thirteen|fourteen|fifteen|twenty|thirty|fifty)"
PEOPLE_PATTERN = re.compile(
    rf"\b({NUMBER_TOKEN})\s+(?:people|persons?|passengers?|students?|workers?|pedestrians?|visitors?|"
    rf"staff|persons? affected|casualties|injured)\b",
    re.I,
)
PEOPLE_APPROX_PATTERN = re.compile(
    r"\b(dozens|scores|several|multiple|a few)\s+(?:of\s+)?(?:people|persons?|passengers?|students?|"
    r"workers?|pedestrians?|visitors?)\b",
    re.I,
)

GENERIC_CHECKLIST = (
    "Verify the location and safest access route with the reporter.",
    "Confirm whether anyone is injured and whether emergency medical assessment is required.",
    "Check for corroborating reports, nearby sensors, or duplicate alerts.",
    "Record the operator decision and any request for further assistance.",
    "Escalate to the duty supervisor for a dispatch decision if the situation worsens.",
)

CHECKLIST_BY_EVENT = {
    EventType.FIRE: (
        "Confirm whether the fire alarm or emergency service request has already been made.",
        "Verify evacuation status and whether anyone is unaccounted for.",
        "Identify the safest access point for responders and any hazardous materials nearby.",
        "Check adjacent buildings or sensors for smoke spread.",
        "Record the duty supervisor's decision and keep the reporter available.",
    ),
    EventType.ROAD_COLLISION: (
        "Confirm the number of vehicles involved and whether anyone is injured.",
        "Check whether the roadway is fully blocked and identify an alternate access route.",
        "Verify whether emergency services have already been requested.",
        "Look for corroborating camera, sensor, or nearby operator reports.",
        "Record the duty supervisor's decision and monitor for secondary collisions.",
    ),
    EventType.MEDICAL: (
        "Confirm responsiveness, breathing status, and whether medical help is already on site.",
        "Verify the exact access point and whether a defibrillator is nearby.",
        "Check for hazards that could affect responders.",
        "Confirm whether emergency medical services have been requested.",
        "Record the duty supervisor's decision and keep the reporter available.",
    ),
    EventType.FLOODING: (
        "Confirm water depth and whether anyone is trapped or at risk.",
        "Identify closed roads, transit impacts, and alternate access routes.",
        "Check for electrical hazards or submerged infrastructure.",
        "Verify whether utilities and the duty supervisor have been notified.",
        "Record the decision and monitor the water level.",
    ),
    EventType.PUBLIC_SAFETY: (
        "Confirm whether anyone is in immediate danger and whether emergency services are already involved.",
        "Clarify the location, description, and direction of travel of any person or item of concern.",
        "Identify a safe perimeter and avoid directing staff toward the hazard.",
        "Check nearby sensors and operator reports for corroboration.",
        "Record the duty supervisor's decision and preserve the audit trail.",
    ),
    EventType.INFRASTRUCTURE_HAZARD: (
        "Confirm whether the area has been isolated and who owns the affected asset.",
        "Check for fire, electrical, or structural risks near the hazard.",
        "Verify whether utility or maintenance teams have been requested.",
        "Identify alternate routes for pedestrians and vehicles.",
        "Record the duty supervisor's decision and monitor for changes.",
    ),
}


@dataclass
class RuleExtraction:
    event_type: str
    hazards: list[str]
    people_affected: int
    location_name: str | None
    latitude: float | None
    longitude: float | None
    summary: str
    checklist: list[str]
    confidence: float
    uncertainties: list[str] = field(default_factory=list)


@dataclass
class ExtractionResult:
    event_type: str
    severity: str
    hazards: list[str]
    people_affected: int
    location_name: str | None
    latitude: float | None
    longitude: float | None
    summary: str
    checklist: list[str]
    confidence: float
    method: str
    model_name: str | None
    uncertainties: list[str]


def _unnegated_match(pattern: re.Pattern[str], text: str) -> bool:
    for match in pattern.finditer(text):
        prefix = text[max(0, match.start() - 34) : match.start()]
        if NO_HAZARD_PREFIX.search(prefix):
            continue
        return True
    return False


def detect_hazards(raw_text: str) -> list[str]:
    return [rule.label for rule in HAZARD_RULES if _unnegated_match(rule.pattern, raw_text)]


def _parse_number(token: str) -> int:
    if token.isdigit():
        return int(token)
    return NUMBER_WORDS.get(token.lower(), 0)


def extract_people(raw_text: str) -> int:
    values = [_parse_number(match.group(1)) for match in PEOPLE_PATTERN.finditer(raw_text)]
    numeric = [value for value in values if value > 0]
    if numeric:
        return min(max(numeric), 5000)
    for match in PEOPLE_APPROX_PATTERN.finditer(raw_text):
        token = match.group(1).lower()
        if token in {"dozens", "scores"}:
            return 24 if token == "dozens" else 40
        if token in {"several", "multiple", "a few"}:
            return 3
    return 0


def classify_event_type(raw_text: str) -> str:
    for event_type, pattern in EVENT_RULES:
        if pattern.search(raw_text):
            return event_type.value
    return EventType.OTHER.value


def classify_severity(
    raw_text: str,
    event_type: str,
    hazards: list[str],
    people_affected: int,
) -> str:
    """Deterministic safety classification, independent of LLM output."""
    high_event = event_type in {
        EventType.FIRE.value,
        EventType.ROAD_COLLISION.value,
        EventType.MEDICAL.value,
        EventType.PUBLIC_SAFETY.value,
        EventType.FLOODING.value,
    }
    critical_hit = (
        bool(CRITICAL_TEXT.search(raw_text))
        or (people_affected >= 20 and (bool(hazards) or high_event))
        or (people_affected >= 10 and event_type == EventType.FIRE.value)
    )
    if critical_hit:
        return Severity.CRITICAL.value

    minor = bool(MINOR_TEXT.search(raw_text))
    hazard_count = len(hazards)
    high_signal = (
        event_type == EventType.FIRE.value
        or any(hazard in HIGH_HAZARDS for hazard in hazards)
        or hazard_count >= 2
        or (high_event and people_affected > 0)
        or ("Floodwater" in hazards and people_affected > 0)
    )
    if high_signal and not (minor and hazard_count == 0):
        return Severity.HIGH.value
    if minor and not high_signal:
        return Severity.LOW.value

    moderate_event = event_type in {
        EventType.INFRASTRUCTURE_HAZARD.value,
        EventType.OBSTRUCTION.value,
        EventType.TRANSIT_DISRUPTION.value,
        EventType.PEDESTRIAN_INCIDENT.value,
    }
    if moderate_event or hazard_count or people_affected:
        return Severity.MODERATE.value
    return Severity.UNKNOWN.value


def resolve_location(
    raw_text: str,
    explicit_location_name: str | None = None,
    latitude: float | None = None,
    longitude: float | None = None,
) -> tuple[str | None, float | None, float | None]:
    if latitude is not None and longitude is not None:
        name = explicit_location_name
        if not name:
            matched_name, _, _ = _match_location(raw_text)
            name = matched_name or "Coordinates supplied by source"
        return truncate(name, 160), latitude, longitude

    if explicit_location_name:
        selected = LOCATION_BY_NAME.get(explicit_location_name)
        if selected:
            return selected.name, selected.latitude, selected.longitude
        return truncate(explicit_location_name, 160), None, None

    name, lat, lng = _match_location(raw_text)
    return name, lat, lng


def _match_location(raw_text: str) -> tuple[str | None, float | None, float | None]:
    lowered = raw_text.lower()
    candidates: list[tuple[int, Any]] = []
    for location in DEMO_LOCATIONS:
        aliases = sorted({location.name.lower(), *location.aliases}, key=len, reverse=True)
        for alias in aliases:
            if re.search(rf"(?<!\w){re.escape(alias)}(?!\w)", lowered):
                candidates.append((len(alias), location))
                break
    if not candidates:
        return None, None, None
    candidates.sort(key=lambda item: item[0], reverse=True)
    best = candidates[0][1]
    return best.name, best.latitude, best.longitude


def checklist_for(event_type: str) -> list[str]:
    base = CHECKLIST_BY_EVENT.get(EventType(event_type), GENERIC_CHECKLIST)
    return list(base[:5])


def summarize_rules(
    raw_text: str,
    event_type: str,
    location_name: str | None,
    hazards: list[str],
    people_affected: int,
) -> str:
    label = EVENT_TYPE_LABELS.get(event_type, "Incident")
    bits = [label]
    if location_name:
        bits.append(f"reported at {location_name}")
    if people_affected:
        bits.append(f"{people_affected} people noted")
    if hazards:
        bits.append("signals: " + ", ".join(hazards[:3]).lower())
    return truncate("; ".join(bits) + ".", 260)


def rule_extraction(
    raw_text: str,
    explicit_location_name: str | None = None,
    latitude: float | None = None,
    longitude: float | None = None,
) -> RuleExtraction:
    clean_text = normalize_ws(raw_text)
    event_type = classify_event_type(clean_text)
    hazards = detect_hazards(clean_text)
    people = extract_people(clean_text)
    location_name, resolved_lat, resolved_lng = resolve_location(
        clean_text, explicit_location_name, latitude, longitude
    )
    uncertainties: list[str] = []
    if not location_name:
        uncertainties.append("Location could not be matched to a known district location.")
    if not people:
        uncertainties.append("Number of people affected was not stated.")
    confidence = 0.62 + (0.1 if location_name else 0) + (0.08 if hazards else 0)
    if event_type != EventType.OTHER.value:
        confidence += 0.08
    return RuleExtraction(
        event_type=event_type,
        hazards=hazards,
        people_affected=people,
        location_name=location_name,
        latitude=resolved_lat,
        longitude=resolved_lng,
        summary=summarize_rules(clean_text, event_type, location_name, hazards, people),
        checklist=checklist_for(event_type),
        confidence=round(min(confidence, 0.9), 2),
        uncertainties=uncertainties,
    )


def normalize_hazard(value: str) -> str | None:
    cleaned = normalize_ws(value).strip(" .;")
    if not cleaned:
        return None
    for allowed in ALLOWED_HAZARDS:
        if cleaned.lower() == allowed.lower():
            return allowed
    return HAZARD_ALIASES.get(cleaned.lower())


def validate_llm_hazards(raw_text: str, proposed: list[str]) -> list[str]:
    """Only keep LLM hazards that our evidence scanner can also see."""
    detected = set(detect_hazards(raw_text))
    validated: list[str] = []
    for item in proposed[:10]:
        canonical = normalize_hazard(item)
        if canonical and canonical in detected and canonical not in validated:
            validated.append(canonical)
    return validated


def sanitize_summary(value: str | None, fallback: str) -> str:
    if not value:
        return fallback
    cleaned = normalize_ws(value).strip().strip('"')
    if not cleaned or len(cleaned) < 8:
        return fallback
    # Strip markdown-ish prefixes but otherwise preserve the model's plain text.
    cleaned = re.sub(r"^[#>*\-\s]+", "", cleaned)
    return truncate(cleaned, 280)


def sanitize_checklist(value: list[str] | None, fallback: list[str]) -> list[str]:
    if not value:
        return fallback
    cleaned: list[str] = []
    for raw_item in value[:6]:
        item = normalize_ws(str(raw_item)).strip(" -\t")
        if len(item) < 8 or len(item) > 180:
            continue
        if re.search(r"\b(?:automatically|auto-dispatch|without confirmation|deploy now)\b", item, re.I):
            continue
        if item not in cleaned:
            cleaned.append(item)
    return cleaned[:5] if cleaned else fallback


def merge_llm_extraction(
    raw_text: str,
    fallback: RuleExtraction,
    payload: dict[str, Any],
    model_name: str,
) -> ExtractionResult:
    """Validate model output and combine it with independent rule signals.

    Severity is always classified locally. People and hazards can only come from
    evidence that appears in the source text. The LLM cannot set priority.
    """
    raw_event = str(payload.get("event_type") or "").strip().lower()
    valid_event_types = {event.value for event in EventType}
    event_type = raw_event if raw_event in valid_event_types else fallback.event_type
    if event_type == EventType.OTHER.value and fallback.event_type != EventType.OTHER.value:
        event_type = fallback.event_type

    hazards = validate_llm_hazards(raw_text, list(payload.get("hazards") or []))
    if not hazards:
        hazards = fallback.hazards
    # The rule scanner remains authoritative for any signal it found.
    for hazard in fallback.hazards:
        if hazard not in hazards:
            hazards.append(hazard)

    people = fallback.people_affected
    try:
        proposed_people = int(payload.get("people_affected") or 0)
    except (TypeError, ValueError):
        proposed_people = 0
    if people == 0 and proposed_people > 0:
        number_evidence = re.search(
            rf"\b({NUMBER_TOKEN})\b", raw_text, re.I
        )
        if number_evidence and _parse_number(number_evidence.group(1)) == proposed_people:
            people = min(proposed_people, 5000)

    location_name, latitude, longitude = fallback.location_name, fallback.latitude, fallback.longitude
    proposed_location = payload.get("location_name")
    if not location_name and isinstance(proposed_location, str):
        clean_location = truncate(proposed_location, 160)
        if clean_location and clean_location.lower() in normalize_ws(raw_text).lower():
            location_name = clean_location

    severity = classify_severity(raw_text, event_type, hazards, people)
    summary = sanitize_summary(payload.get("summary") if isinstance(payload.get("summary"), str) else None, fallback.summary)
    checklist = sanitize_checklist(
        payload.get("checklist") if isinstance(payload.get("checklist"), list) else None,
        fallback.checklist,
    )

    uncertainties = list(fallback.uncertainties)
    proposed_uncertainties = payload.get("uncertainties")
    if isinstance(proposed_uncertainties, list):
        for item in proposed_uncertainties[:4]:
            text = truncate(str(item), 140)
            if text and text not in uncertainties:
                uncertainties.append(text)

    try:
        model_confidence = float(payload.get("confidence", 0.7))
    except (TypeError, ValueError):
        model_confidence = 0.7
    confidence = max(0.35, min(0.92, (fallback.confidence + model_confidence) / 2))

    return ExtractionResult(
        event_type=event_type,
        severity=severity,
        hazards=hazards[:10],
        people_affected=people,
        location_name=location_name,
        latitude=latitude,
        longitude=longitude,
        summary=summary,
        checklist=checklist,
        confidence=round(confidence, 2),
        method="hybrid",
        model_name=model_name,
        uncertainties=uncertainties[:6],
    )


def finish_rule_extraction(raw_text: str, rules: RuleExtraction) -> ExtractionResult:
    severity = classify_severity(raw_text, rules.event_type, rules.hazards, rules.people_affected)
    return ExtractionResult(
        event_type=rules.event_type,
        severity=severity,
        hazards=rules.hazards,
        people_affected=rules.people_affected,
        location_name=rules.location_name,
        latitude=rules.latitude,
        longitude=rules.longitude,
        summary=rules.summary,
        checklist=rules.checklist,
        confidence=rules.confidence,
        method="rules",
        model_name=None,
        uncertainties=rules.uncertainties[:6],
    )
