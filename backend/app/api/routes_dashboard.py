from __future__ import annotations

from collections import Counter
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import get_db
from ..domain.geo import get_district
from ..domain.taxonomy import BAND_META, CATEGORY_META, Status
from ..models import DuplicateLink, Incident, utcnow
from ..serializers import effective_band, iso, map_point, serialize_incident

router = APIRouter(tags=["dashboard"])

ACTIVE_STATUSES = (Status.new, Status.acknowledged, Status.in_progress)


@router.get("/dashboard/summary")
def dashboard_summary(session: Session = Depends(get_db)) -> dict:
    active = list(session.scalars(select(Incident).where(Incident.status.in_(ACTIVE_STATUSES))))
    bands = Counter(effective_band(incident) for incident in active)
    by_status = Counter(incident.status for incident in active)
    by_category = Counter(incident.category for incident in active)

    # The console reports "since 00:00 IST". IST has no daylight saving time,
    # so a fixed offset is exact and avoids depending on a system tz database.
    ist = timezone(timedelta(hours=5, minutes=30))
    start_of_day = (
        datetime.now(ist)
        .replace(hour=0, minute=0, second=0, microsecond=0)
        .astimezone(timezone.utc)
    )
    resolved_today = int(
        session.scalar(
            select(func.count(Incident.id)).where(Incident.resolved_at >= start_of_day)
        )
        or 0
    )
    awaiting_review = int(
        session.scalar(
            select(func.count(DuplicateLink.id)).where(DuplicateLink.status == "suggested")
        )
        or 0
    )
    # JSON columns are stored as text in SQLite, so "{}" has a non-zero length.
    # Count non-empty brief objects rather than non-empty strings.
    briefs_ready = sum(
        1 for brief in session.scalars(select(Incident.ai_brief)) if isinstance(brief, dict) and brief
    )
    unacknowledged = by_status.get(Status.new, 0)

    oldest = None
    if active:
        oldest = min(active, key=lambda item: _as_utc(item.created_at))
    oldest_minutes = None
    if oldest is not None:
        oldest_minutes = int((datetime.now(timezone.utc) - _as_utc(oldest.created_at)).total_seconds() / 60)

    return {
        "active_count": len(active),
        "unacknowledged": unacknowledged,
        "p1_count": bands.get("P1", 0),
        "p2_count": bands.get("P2", 0),
        "awaiting_review": awaiting_review,
        "resolved_today": resolved_today,
        "briefs_ready": briefs_ready,
        "oldest_open_minutes": oldest_minutes,
        "by_status": {key: by_status.get(key, 0) for key in Status},
        "by_category": [
            {
                "category": category,
                "label": CATEGORY_META.get(category, CATEGORY_META["other"])["label"],
                "count": count,
            }
            for category, count in by_category.most_common()
        ],
        "bands": {
            band: {
                "label": BAND_META[band]["label"],
                "count": bands.get(band, 0),
            }
            for band in ("P1", "P2", "P3", "P4")
        },
        "generated_at": iso(utcnow()),
    }


@router.get("/map/incidents")
def map_incidents(session: Session = Depends(get_db)) -> dict:
    active = list(session.scalars(select(Incident).where(Incident.status.in_(ACTIVE_STATUSES))))
    active = [incident for incident in active if incident.lat is not None and incident.lon is not None]
    points = [map_point(session, incident) for incident in active]
    district = get_district()

    if points:
        lats = [point["lat"] for point in points]
        lons = [point["lon"] for point in points]
        bounds = {
            "min_lat": min(lats),
            "max_lat": max(lats),
            "min_lon": min(lons),
            "max_lon": max(lons),
        }
    else:
        (min_lat, min_lon), (max_lat, max_lon) = district.bbox
        bounds = {"min_lat": min_lat, "max_lat": max_lat, "min_lon": min_lon, "max_lon": max_lon}

    return {
        "points": points,
        "bounds": bounds,
        "center": {"lat": district.center_lat, "lon": district.center_lon},
        "district": district.name,
        "generated_at": iso(utcnow()),
    }


@router.get("/export/incidents")
def export_incidents(session: Session = Depends(get_db)) -> dict:
    incidents = list(session.scalars(select(Incident).order_by(Incident.created_at.desc()).limit(500)))
    return {
        "exported_at": iso(utcnow()),
        "count": len(incidents),
        "items": [serialize_incident(session, incident, detail=True) for incident in incidents],
        "notice": "Operator console export. Contains raw alert text and audit history; handle as sensitive.",
    }


def _as_utc(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
