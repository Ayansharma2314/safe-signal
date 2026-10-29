"""Shared domain vocabulary and demo geography."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Final


class SourceType(str, Enum):
    OPERATOR = "operator"
    IOT_SIMULATED = "iot_simulated"


class IncidentStatus(str, Enum):
    NEW = "new"
    ACKNOWLEDGED = "acknowledged"
    RESPONDING = "responding"
    RESOLVED = "resolved"


UNRESOLVED_STATUSES: Final = (
    IncidentStatus.NEW.value,
    IncidentStatus.ACKNOWLEDGED.value,
    IncidentStatus.RESPONDING.value,
)

STATUS_LABELS: Final = {
    "new": "New",
    "acknowledged": "Acknowledged",
    "responding": "Responding",
    "resolved": "Resolved",
}

SOURCE_LABELS: Final = {
    "operator": "Human operator",
    "iot_simulated": "Simulated IoT",
}


class EventType(str, Enum):
    ROAD_COLLISION = "road_collision"
    PEDESTRIAN_INCIDENT = "pedestrian_incident"
    FIRE = "fire"
    MEDICAL = "medical"
    INFRASTRUCTURE_HAZARD = "infrastructure_hazard"
    OBSTRUCTION = "obstruction"
    FLOODING = "flooding"
    PUBLIC_SAFETY = "public_safety"
    TRANSIT_DISRUPTION = "transit_disruption"
    OTHER = "other"


EVENT_TYPE_LABELS: Final = {
    "road_collision": "Road collision",
    "pedestrian_incident": "Pedestrian incident",
    "fire": "Fire / smoke",
    "medical": "Medical emergency",
    "infrastructure_hazard": "Infrastructure hazard",
    "obstruction": "Access obstruction",
    "flooding": "Flooding / water",
    "public_safety": "Public safety",
    "transit_disruption": "Transit disruption",
    "other": "Other",
}

RELATED_EVENT_TYPES: Final = {
    "road_collision": {"pedestrian_incident", "obstruction", "transit_disruption"},
    "pedestrian_incident": {"road_collision", "medical", "public_safety"},
    "fire": {"infrastructure_hazard", "public_safety"},
    "medical": {"pedestrian_incident", "public_safety"},
    "infrastructure_hazard": {"fire", "obstruction", "flooding"},
    "obstruction": {"road_collision", "infrastructure_hazard", "transit_disruption"},
    "flooding": {"infrastructure_hazard", "obstruction"},
    "public_safety": {"medical", "fire", "pedestrian_incident"},
    "transit_disruption": {"obstruction", "road_collision"},
    "other": set(),
}


class Severity(str, Enum):
    CRITICAL = "critical"
    HIGH = "high"
    MODERATE = "moderate"
    LOW = "low"
    UNKNOWN = "unknown"


SEVERITY_LABELS: Final = {
    "critical": "Critical",
    "high": "High",
    "moderate": "Moderate",
    "low": "Low",
    "unknown": "Unclassified",
}

SEVERITY_POINTS: Final = {
    "critical": 40,
    "high": 32,
    "moderate": 20,
    "low": 10,
    "unknown": 16,
}

PRIORITY_LABELS: Final = {
    "P1": "Immediate",
    "P2": "High",
    "P3": "Moderate",
    "P4": "Low",
}

PRIORITY_BANDS: Final = (
    {"level": "P1", "label": "Immediate", "min_score": 75, "max_score": 100},
    {"level": "P2", "label": "High", "min_score": 55, "max_score": 74},
    {"level": "P3", "label": "Moderate", "min_score": 35, "max_score": 54},
    {"level": "P4", "label": "Low", "min_score": 0, "max_score": 34},
)

EXTRACTION_METHOD_LABELS: Final = {
    "llm": "External LLM",
    "rules": "Offline rules",
    "rules_fallback": "Offline fallback",
    "hybrid": "LLM + validation",
}


@dataclass(frozen=True)
class DemoLocation:
    name: str
    latitude: float
    longitude: float
    aliases: tuple[str, ...]
    exposure_tags: tuple[str, ...]


# The MVP ships with a fictional "Harborview District" demo geography. Coordinates
# point at Vancouver, Canada so tiles can render, but do not describe real incidents.
DEMO_LOCATIONS: Final = (
    DemoLocation(
        name="Harborview Transit Hub",
        latitude=49.2827,
        longitude=-123.1207,
        aliases=("transit hub", "harborview station", "station", "bus loop"),
        exposure_tags=("major transit hub",),
    ),
    DemoLocation(
        name="North Gate",
        latitude=49.2868,
        longitude=-123.1170,
        aliases=("north gate", "north entrance"),
        exposure_tags=("vehicle and pedestrian interface",),
    ),
    DemoLocation(
        name="Central Plaza",
        latitude=49.2820,
        longitude=-123.1140,
        aliases=("central plaza", "the plaza", "main plaza"),
        exposure_tags=("public gathering area",),
    ),
    DemoLocation(
        name="Riverside Walk",
        latitude=49.2794,
        longitude=-123.1210,
        aliases=("riverside walk", "river walk", "riverside path"),
        exposure_tags=("pedestrian area",),
    ),
    DemoLocation(
        name="Innovation Tower",
        latitude=49.2844,
        longitude=-123.1128,
        aliases=("innovation tower", "innovation centre", "innovation center", "tower"),
        exposure_tags=("high-occupancy building",),
    ),
    DemoLocation(
        name="Beta Parking",
        latitude=49.2802,
        longitude=-123.1176,
        aliases=("beta parking", "parking garage b", "beta garage"),
        exposure_tags=("parking structure",),
    ),
    DemoLocation(
        name="East Dock",
        latitude=49.2785,
        longitude=-123.1085,
        aliases=("east dock", "dock road", "loading dock"),
        exposure_tags=("service access route",),
    ),
    DemoLocation(
        name="Harborview General Hospital",
        latitude=49.2848,
        longitude=-123.1244,
        aliases=("harborview general", "general hospital", "hospital"),
        exposure_tags=("healthcare facility",),
    ),
    DemoLocation(
        name="Cedar Elementary",
        latitude=49.2877,
        longitude=-123.1102,
        aliases=("cedar elementary", "elementary school", "school zone"),
        exposure_tags=("school zone",),
    ),
    DemoLocation(
        name="Warehouse Row",
        latitude=49.2810,
        longitude=-123.1260,
        aliases=("warehouse row", "warehouse", "service lane"),
        exposure_tags=("industrial service area",),
    ),
)

LOCATION_BY_NAME: Final = {location.name: location for location in DEMO_LOCATIONS}

DASHBOARD_CENTER: Final = {"latitude": 49.2823, "longitude": -123.1165, "zoom": 15}


DISCLAIMER: Final = (
    "SafeSignal AI is a decision-support prototype. It does not dispatch emergency "
    "services, control traffic infrastructure, or replace a human operator."
)
