"""Duplicate-alert detection.

Deliberately simple and explainable: geographic proximity, time proximity and
text overlap. The result is advisory. High-confidence matches are linked as
corroborating reports automatically; mid-confidence matches wait for a human.
"""

from __future__ import annotations

import math
import re
import unicodedata
from dataclasses import dataclass
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..models import Incident
from .geo import haversine_m

ACTIVE_STATUSES = ("new", "acknowledged", "in_progress")

_STOPWORDS = {
    "the", "a", "an", "and", "or", "of", "to", "in", "on", "at", "is", "are", "was",
    "were", "be", "been", "being", "for", "with", "by", "from", "near", "into", "over",
    "after", "before", "this", "that", "there", "here", "has", "have", "had", "it", "its",
    "as", "we", "our", "they", "their", "he", "she", "his", "her", "you", "your", "i",
    "reported", "report", "please", "about", "around", "approximately", "still", "now",
    "very", "just", "some", "any", "can", "could", "would", "should", "may", "might",
    "one", "two", "three", "person", "people", "incident", "situation", "current",
    "currently", "location", "area", "street", "road", "avenue",
}

_CJK_RE = re.compile(r"[\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff]")
_TOKEN_RE = re.compile(r"[a-z0-9]+")
_JP_TOKEN_RE = re.compile(r"[\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff]{2,}")


@dataclass(frozen=True)
class DuplicateCandidate:
    incident: Incident
    score: float
    distance_m: float
    minutes_apart: float
    text_similarity: float
    reasons: tuple[str, ...]


def _normalize(text: str) -> str:
    text = unicodedata.normalize("NFKC", text or "").lower()
    text = re.sub(r"https?://\S+", " ", text)
    text = re.sub(r"[^\w\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def _tokens(text: str) -> set[str]:
    normalized = _normalize(text)
    tokens = {token for token in _TOKEN_RE.findall(normalized) if len(token) > 2 and token not in _STOPWORDS}
    if _CJK_RE.search(normalized):
        for chunk in _JP_TOKEN_RE.findall(normalized):
            tokens.add(chunk)
            for index in range(len(chunk) - 1):
                tokens.add(chunk[index : index + 2])
    return tokens


def _character_trigrams(text: str) -> set[str]:
    cleaned = _normalize(text).replace(" ", "")
    if len(cleaned) < 3:
        return set()
    return {cleaned[index : index + 3] for index in range(len(cleaned) - 2)}


def _dice(left: set[str], right: set[str]) -> float:
    if not left or not right:
        return 0.0
    return 2 * len(left & right) / (len(left) + len(right))


def text_similarity(left: str, right: str) -> float:
    left_tokens, right_tokens = _tokens(left), _tokens(right)
    jaccard = len(left_tokens & right_tokens) / len(left_tokens | right_tokens) if left_tokens | right_tokens else 0.0
    trigram = _dice(_character_trigrams(left), _character_trigrams(right))
    containment = (
        len(left_tokens & right_tokens) / min(len(left_tokens), len(right_tokens))
        if left_tokens and right_tokens
        else 0.0
    )
    return round(min(1.0, 0.40 * jaccard + 0.30 * trigram + 0.30 * containment), 4)


def _as_utc(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def _category_group(category: str) -> str:
    return {
        "collision": "road",
        "hazard": "road",
        "congestion": "road",
        "infrastructure": "road",
        "flood": "water_weather",
        "weather": "water_weather",
        "medical": "medical",
        "fire": "fire",
        "crime": "security",
    }.get(category, "other")


def find_duplicate_candidates(
    session: Session,
    *,
    text: str,
    category: str,
    lat: float,
    lon: float,
    occurred_at: datetime | None,
    exclude_id: int | None = None,
) -> list[DuplicateCandidate]:
    settings = get_settings()
    radius_m = settings.dedupe_radius_meters
    window_min = settings.dedupe_window_minutes
    reference_time = occurred_at or datetime.now(timezone.utc)
    reference_time = _as_utc(reference_time)

    candidates: list[DuplicateCandidate] = []
    stmt = select(Incident).where(Incident.status.in_(ACTIVE_STATUSES), Incident.lat.is_not(None))
    if exclude_id is not None:
        stmt = stmt.where(Incident.id != exclude_id)
    for incident in session.scalars(stmt):
        if incident.lat is None or incident.lon is None:
            continue
        distance = haversine_m(lat, lon, incident.lat, incident.lon)
        if distance > radius_m:
            continue
        incident_time = _as_utc(incident.occurred_at or incident.reported_at)
        minutes = abs((reference_time - incident_time).total_seconds()) / 60.0
        if minutes > window_min:
            continue

        similarity = text_similarity(text, incident.title + " " + _report_text(incident))
        geo_score = max(0.0, 1.0 - distance / radius_m)
        time_score = max(0.0, 1.0 - minutes / window_min)
        score = 0.40 * geo_score + 0.25 * time_score + 0.35 * similarity

        if category == incident.category:
            score += 0.05
        elif _category_group(category) == _category_group(incident.category):
            score += 0.02
        else:
            score -= 0.12
        score = round(min(1.0, max(0.0, score)), 4)
        if score < settings.dedupe_review_threshold:
            continue
        if similarity < settings.dedupe_min_text_similarity_for_review:
            continue

        distance_text = "same mapped point" if distance < 5 else f"{distance:.0f} m apart"
        reasons = [
            f"{distance_text} (radius {radius_m:.0f} m)",
            f"{minutes:.0f} min apart (window {window_min:.0f} min)",
            f"{similarity * 100:.0f}% text similarity",
        ]
        if category == incident.category:
            reasons.append(f"same category ({category})")
        elif _category_group(category) == _category_group(incident.category):
            reasons.append(f"related category ({incident.category})")

        candidates.append(
            DuplicateCandidate(
                incident=incident,
                score=score,
                distance_m=round(distance, 1),
                minutes_apart=round(minutes, 1),
                text_similarity=round(similarity, 4),
                reasons=tuple(reasons),
            )
        )

    candidates.sort(key=lambda candidate: candidate.score, reverse=True)
    return candidates


def _report_text(incident: Incident) -> str:
    return " ".join(report.raw_text for report in incident.reports)


def time_ago_minutes(value: datetime | None) -> float:
    if value is None:
        return math.inf
    return (datetime.now(timezone.utc) - _as_utc(value)).total_seconds() / 60.0
