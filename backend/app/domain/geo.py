"""Offline geocoding against a small, auditable landmark gazetteer.

No external geocoding service is called. This keeps demos reproducible and
avoids leaking incident text to third parties beyond the configured LLM.
"""

from __future__ import annotations

import json
import math
import re
import unicodedata
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

GAZETTEER_PATH = Path(__file__).resolve().parent.parent / "data" / "gazetteer.json"
DEFAULT_SENSITIVITY = 0.5


@dataclass(frozen=True)
class Landmark:
    id: str
    name: str
    aliases: tuple[str, ...]
    lat: float
    lon: float
    sensitivity: float
    tags: tuple[str, ...]


@dataclass(frozen=True)
class LocationResolution:
    lat: float
    lon: float
    label: str
    text: str
    precision: str  # exact | landmark | approximate
    sensitivity: float
    confidence: float
    matched_id: str | None = None
    notes: tuple[str, ...] = ()


@dataclass(frozen=True)
class District:
    name: str
    short_name: str
    center_lat: float
    center_lon: float
    bbox: tuple[tuple[float, float], tuple[float, float]]


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFKC", text or "").lower()
    text = re.sub(r"[\u3000]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


@lru_cache
def _gazetteer() -> tuple[District, tuple[Landmark, ...]]:
    raw = json.loads(GAZETTEER_PATH.read_text(encoding="utf-8"))
    city = raw["city"]
    district = District(
        name=city["name"],
        short_name=city["short_name"],
        center_lat=city["center"][0],
        center_lon=city["center"][1],
        bbox=(tuple(city["bbox"][0]), tuple(city["bbox"][1])),  # type: ignore[arg-type]
    )
    landmarks = tuple(
        Landmark(
            id=item["id"],
            name=item["name"],
            aliases=tuple(normalize(alias) for alias in item["aliases"]),
            lat=float(item["lat"]),
            lon=float(item["lon"]),
            sensitivity=float(item["sensitivity"]),
            tags=tuple(item.get("tags", [])),
        )
        for item in raw["landmarks"]
    )
    return district, landmarks


def get_district() -> District:
    return _gazetteer()[0]


def get_landmarks() -> tuple[Landmark, ...]:
    return _gazetteer()[1]


def haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    radius = 6_371_000.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lon2 - lon1)
    a = math.sin(d_phi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2) ** 2
    return 2 * radius * math.asin(math.sqrt(a))


def inside_district(lat: float, lon: float) -> bool:
    district = get_district()
    (min_lat, min_lon), (max_lat, max_lon) = district.bbox
    return min_lat <= lat <= max_lat and min_lon <= lon <= max_lon


def _nearest_landmark(lat: float, lon: float, max_meters: float = 300.0) -> tuple[Landmark, float] | None:
    best: tuple[Landmark, float] | None = None
    for landmark in get_landmarks():
        distance = haversine_m(lat, lon, landmark.lat, landmark.lon)
        if distance <= max_meters and (best is None or distance < best[1]):
            best = (landmark, distance)
    return best


def _match_landmark(text: str) -> tuple[Landmark, str] | None:
    """Match the earliest, then longest, known alias that appears in the text."""
    haystack = normalize(text)
    if not haystack:
        return None
    matches: list[tuple[int, int, Landmark, str]] = []
    for landmark in get_landmarks():
        for alias in landmark.aliases:
            position = haystack.find(alias) if alias else -1
            if position >= 0:
                matches.append((position, -len(alias), landmark, alias))
    if not matches:
        return None
    matches.sort(key=lambda item: (item[0], item[1], -item[2].sensitivity))
    return matches[0][2], matches[0][3]


def resolve_location(
    text: str | None,
    lat: float | None = None,
    lon: float | None = None,
) -> LocationResolution:
    """Resolve a location from explicit coordinates or free text.

    Returns the district centroid as an explicitly-labelled approximate
    fallback so downstream scoring and the map never fabricate precision.
    """
    district = get_district()
    text = (text or "").strip()
    notes: list[str] = []

    if lat is not None and lon is not None:
        landmark = _nearest_landmark(lat, lon)
        if not inside_district(lat, lon):
            notes.append("Coordinates fall outside the configured pilot district.")
        if landmark:
            nearest, distance = landmark
            if distance <= 120:
                label = nearest.name
            else:
                label = f"Within {int(round(distance / 50) * 50)} m of {nearest.name}"
            sensitivity = nearest.sensitivity
        else:
            label = f"{lat:.4f}, {lon:.4f}"
            sensitivity = DEFAULT_SENSITIVITY
            notes.append("Address could not be matched to a gazetteer landmark.")
        return LocationResolution(
            lat=lat,
            lon=lon,
            label=label,
            text=text or label,
            precision="exact",
            sensitivity=sensitivity,
            confidence=0.95 if not notes else 0.75,
            notes=tuple(notes),
        )

    matched = _match_landmark(text)
    if matched:
        landmark, alias = matched
        confidence = 0.9 if len(alias) >= 8 else 0.82
        return LocationResolution(
            lat=landmark.lat,
            lon=landmark.lon,
            label=landmark.name,
            text=text or landmark.name,
            precision="landmark",
            sensitivity=landmark.sensitivity,
            confidence=confidence,
            matched_id=landmark.id,
            notes=("Location resolved to gazetteer landmark centroid.",) if text else (),
        )

    if text:
        notes.append("No gazetteer landmark matched; district centroid used.")
    else:
        notes.append("No location supplied; district centroid used.")
    return LocationResolution(
        lat=district.center_lat,
        lon=district.center_lon,
        label=f"{district.short_name} (approximate)",
        text=text,
        precision="approximate",
        sensitivity=DEFAULT_SENSITIVITY,
        confidence=0.2,
        notes=tuple(notes),
    )
