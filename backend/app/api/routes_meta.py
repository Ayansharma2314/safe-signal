from __future__ import annotations

from urllib.parse import urlparse

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import get_db
from ..domain.geo import get_district
from ..domain.prioritization import CRITICAL_FLOOR, FACTOR_LABELS, SCORING_MODEL_VERSION, WEIGHTS
from ..domain.taxonomy import (
    BAND_META,
    CATEGORY_META,
    CATEGORY_ORDER,
    RESOLUTION_CODES,
    SEVERITY_META,
    SOURCE_META,
    STATUS_META,
    Band,
    Severity,
    Source,
    Status,
)

router = APIRouter(tags=["system"])


@router.get("/config")
def get_config() -> dict:
    settings = get_settings()
    district = get_district()
    host = ""
    if settings.llm_base_url:
        try:
            host = urlparse(settings.llm_base_url).netloc
        except ValueError:
            host = ""

    return {
        "app": {
            "name": settings.app_name,
            "version": settings.app_version,
            "environment": settings.environment,
            "demo_enabled": settings.enable_demo_endpoints,
        },
        "city": {
            "name": district.name,
            "short_name": district.short_name,
            "center": {"lat": district.center_lat, "lon": district.center_lon},
            "bbox": {
                "min_lat": district.bbox[0][0],
                "min_lon": district.bbox[0][1],
                "max_lat": district.bbox[1][0],
                "max_lon": district.bbox[1][1],
            },
        },
        "llm": {
            "enabled": settings.llm_enabled,
            "configured": settings.llm_configured,
            "model": settings.llm_model,
            "base_host": host,
            "purpose": "Information extraction, brief summaries, draft checklists only.",
        },
        "scoring": {
            "model_version": SCORING_MODEL_VERSION,
            "critical_floor": CRITICAL_FLOOR,
            "weights": [
                {
                    "key": key,
                    "label": FACTOR_LABELS.get(key, key),
                    "weight": weight,
                    "percent": round(weight * 100),
                }
                for key, weight in WEIGHTS.items()
            ],
            "bands": [
                {"key": band.value, "label": BAND_META[band]["label"], "min": BAND_META[band]["min"]}
                for band in (Band.P1, Band.P2, Band.P3, Band.P4)
            ],
        },
        "dedupe": {
            "radius_meters": settings.dedupe_radius_meters,
            "window_minutes": settings.dedupe_window_minutes,
            "review_threshold": settings.dedupe_review_threshold,
            "auto_link_threshold": settings.dedupe_auto_merge_threshold,
            "min_text_similarity_for_review": settings.dedupe_min_text_similarity_for_review,
        },
        "taxonomy": {
            "categories": [
                {
                    "key": category,
                    "label": CATEGORY_META[category]["label"],
                    "short": CATEGORY_META[category]["short"],
                    "impact": CATEGORY_META[category]["impact"],
                    "baseline_severity": CATEGORY_META[category]["baseline_severity"],
                }
                for category in CATEGORY_ORDER
            ],
            "sources": [
                {
                    "key": source.value,
                    "label": SOURCE_META[source]["label"],
                    "short": SOURCE_META[source]["short"],
                    "reliability": SOURCE_META[source]["reliability"],
                }
                for source in Source
            ],
            "statuses": [
                {"key": status.value, "label": STATUS_META[status]["label"], "color": STATUS_META[status]["color"]}
                for status in Status
            ],
            "severities": [
                {
                    "key": severity.value,
                    "label": SEVERITY_META[severity]["label"],
                    "rank": SEVERITY_META[severity]["rank"],
                    "color": SEVERITY_META[severity]["color"],
                }
                for severity in (Severity.S1, Severity.S2, Severity.S3, Severity.S4)
            ],
            "resolution_codes": [
                {"code": code, "label": label} for code, label in RESOLUTION_CODES.items()
            ],
        },
        "guarantees": {
            "autonomous_dispatch_enabled": False,
            "traffic_control_enabled": False,
            "llm_can_set_priority": False,
            "human_review_required": True,
        },
    }


@router.get("/health")
def health(session: Session = Depends(get_db)) -> dict:
    settings = get_settings()
    session.execute(text("SELECT 1"))
    return {
        "status": "ok",
        "version": settings.app_version,
        "database": "ok",
        "environment": settings.environment,
        "llm": {
            "enabled": settings.llm_enabled,
            "configured": settings.llm_configured,
            "model": settings.llm_model if settings.llm_enabled else None,
        },
        "autonomous_dispatch_enabled": False,
        "traffic_control_enabled": False,
        "time": __import__("datetime").datetime.now(__import__("datetime").timezone.utc).isoformat(),
    }


@router.get("/sample-alerts")
def sample_alerts() -> dict:
    return {
        "items": [
            {
                "id": "operator-collision",
                "label": "Operator · collision",
                "source": "operator",
                "text": "Two-car collision on Meiji-dori near Shibuya Station. One driver is trapped and bleeding. Eastbound lane is blocked.",
                "location_text": "Meiji-dori near Shibuya Station",
            },
            {
                "id": "cctv-smoke",
                "label": "CCTV · smoke",
                "source": "cctv",
                "text": "Camera 7 reports thick smoke from a ventilation shaft at Shibuya Station. Staff are moving passengers toward Hachiko Square. No injuries reported.",
                "location_text": "Shibuya Station",
            },
            {
                "id": "sensor-flood",
                "label": "Sensor · flooding",
                "source": "sensor",
                "text": "Water sensor reports 20 cm of standing water at the Miyashita Park underpass. Pedestrian route impassable, water still rising.",
                "location_text": "Miyashita Park",
            },
        ]
    }
