"""Transparent fuzzy matching for possible duplicate alerts.

A score is advisory only. SafeSignal never merges reports without a human
decision, and every decision is written to the audit trail.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from datetime import datetime
from difflib import SequenceMatcher
from typing import Any

from app.domain import EVENT_TYPE_LABELS, RELATED_EVENT_TYPES
from app.utils import normalize_ws

STOP_WORDS = {
    "a",
    "an",
    "and",
    "are",
    "as",
    "at",
    "be",
    "been",
    "by",
    "for",
    "from",
    "has",
    "have",
    "in",
    "is",
    "it",
    "near",
    "of",
    "on",
    "or",
    "reported",
    "reports",
    "the",
    "to",
    "was",
    "with",
}
TOKEN_PATTERN = re.compile(r"[a-z0-9]+")


@dataclass(frozen=True)
class DuplicateMatch:
    candidate_id: str
    score: float
    reasons: list[dict[str, Any]]


def normalize_tokens(text: str) -> list[str]:
    return [token for token in TOKEN_PATTERN.findall(text.lower()) if token not in STOP_WORDS and len(token) > 1]


def text_similarity(left: str, right: str) -> float:
    left_tokens = set(normalize_tokens(left))
    right_tokens = set(normalize_tokens(right))
    if not left_tokens or not right_tokens:
        return 0.0
    jaccard = len(left_tokens & right_tokens) / len(left_tokens | right_tokens)
    sequence = SequenceMatcher(None, " ".join(sorted(left_tokens)), " ".join(sorted(right_tokens))).ratio()
    return min(1.0, (jaccard * 0.65) + (sequence * 0.35))


def location_similarity(
    lat_a: float | None,
    lng_a: float | None,
    name_a: str | None,
    lat_b: float | None,
    lng_b: float | None,
    name_b: str | None,
) -> tuple[float, str]:
    if None not in (lat_a, lng_a, lat_b, lng_b):
        distance = haversine_m(lat_a, lng_a, lat_b, lng_b)  # type: ignore[arg-type]
        if distance <= 50:
            return 25.0, f"Locations are about {round(distance)} m apart."
        if distance <= 150:
            return 21.0, f"Locations are about {round(distance)} m apart."
        if distance <= 400:
            return 15.0, f"Locations are about {round(distance)} m apart."
        if distance <= 1000:
            return 8.0, f"Locations are about {round(distance)} m apart."
        return 0.0, f"Locations are about {round(distance)} m apart."
    if name_a and name_b:
        if name_a.strip().lower() == name_b.strip().lower():
            return 25.0, f"Both alerts name {name_a}."
        ratio = SequenceMatcher(None, name_a.lower(), name_b.lower()).ratio()
        points = round(20 * ratio, 1)
        return points, f"Location names are {round(ratio * 100)}% similar."
    return 0.0, "No comparable location information."


def haversine_m(lat_a: float, lng_a: float, lat_b: float, lng_b: float) -> float:
    radius = 6_371_000
    phi_a = math.radians(lat_a)
    phi_b = math.radians(lat_b)
    delta_phi = math.radians(lat_b - lat_a)
    delta_lambda = math.radians(lng_b - lng_a)
    value = (
        math.sin(delta_phi / 2) ** 2
        + math.cos(phi_a) * math.cos(phi_b) * math.sin(delta_lambda / 2) ** 2
    )
    return 2 * radius * math.asin(math.sqrt(value))


def time_points(created_a: datetime, created_b: datetime) -> tuple[float, str]:
    minutes = abs((created_a - created_b).total_seconds()) / 60
    if minutes <= 30:
        return 10.0, "Reports are within 30 minutes of each other."
    if minutes <= 120:
        return 8.0, "Reports are within two hours of each other."
    if minutes <= 720:
        return 5.0, "Reports are within twelve hours of each other."
    return 2.0, f"Reports are about {round(minutes / 60)} hours apart."


def duplicate_score(
    *,
    event_type_a: str,
    event_type_b: str,
    text_a: str,
    text_b: str,
    lat_a: float | None,
    lng_a: float | None,
    name_a: str | None,
    lat_b: float | None,
    lng_b: float | None,
    name_b: str | None,
    created_a: datetime,
    created_b: datetime,
) -> tuple[float, list[dict[str, Any]]]:
    if event_type_a == event_type_b:
        event_points, event_reason = 35.0, "Same event type."
    elif event_type_b in RELATED_EVENT_TYPES.get(event_type_a, set()):
        event_points, event_reason = 15.0, "Related event types."
    else:
        event_points, event_reason = 0.0, "Different, unrelated event types."

    similarity = text_similarity(text_a, text_b)
    text_points = round(similarity * 30, 1)
    location_points, location_reason = location_similarity(
        lat_a, lng_a, name_a, lat_b, lng_b, name_b
    )
    temporal_points, temporal_reason = time_points(created_a, created_b)

    reasons = [
        {
            "key": "event_type",
            "label": "Event type",
            "points": event_points,
            "max_points": 35,
            "detail": event_reason,
        },
        {
            "key": "text",
            "label": "Report language",
            "points": text_points,
            "max_points": 30,
            "detail": f"Report wording is {round(similarity * 100)}% similar.",
        },
        {
            "key": "location",
            "label": "Location",
            "points": location_points,
            "max_points": 25,
            "detail": location_reason,
        },
        {
            "key": "time",
            "label": "Time proximity",
            "points": temporal_points,
            "max_points": 10,
            "detail": temporal_reason,
        },
    ]
    total = round(sum(float(reason["points"]) for reason in reasons), 1)
    return min(total, 100.0), reasons


def short_event_label(event_type: str) -> str:
    return EVENT_TYPE_LABELS.get(event_type, "Incident")
