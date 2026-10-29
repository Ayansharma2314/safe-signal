"""Deterministic priority scoring.

This module is the only place a priority score is produced. It intentionally
cannot be reached by the LLM: the LLM provides structured observations, this
code turns them into a transparent, repeatable score.
"""

from __future__ import annotations

from typing import Any

from .taxonomy import (
    BAND_META,
    CATEGORY_META,
    FLAG_LABELS,
    FLAG_SEVERITY,
    PEOPLE_RAW,
    SEVERITY_META,
    SOURCE_META,
    Band,
    Severity,
    band_for_score,
    category_label,
    severity_rank,
)

SCORING_MODEL_VERSION = "1.0.0"

WEIGHTS: dict[str, float] = {
    "severity": 0.35,
    "category_impact": 0.20,
    "people_at_risk": 0.15,
    "location_sensitivity": 0.10,
    "corroboration": 0.10,
    "source_reliability": 0.10,
}

FACTOR_LABELS: dict[str, str] = {
    "severity": "Assessed severity",
    "category_impact": "Incident type impact",
    "people_at_risk": "People at risk",
    "location_sensitivity": "Location sensitivity",
    "corroboration": "Source corroboration",
    "source_reliability": "Source reliability",
}

SEVERITY_RAW: dict[str, float] = {
    Severity.S1: 1.0,
    Severity.S2: 0.75,
    Severity.S3: 0.45,
    Severity.S4: 0.20,
}

CORROBORATION_RAW: dict[int, float] = {1: 0.35, 2: 0.60, 3: 0.80}
CORROBORATION_RAW_MANY = 1.0

CRITICAL_FLOOR = 80


def corroboration_factor(report_count: int) -> tuple[float, str]:
    count = max(1, report_count)
    raw = CORROBORATION_RAW.get(count, CORROBORATION_RAW_MANY)
    if count == 1:
        evidence = "Single source report"
    else:
        evidence = f"{count} corroborating reports"
    return raw, evidence


def decide_severity(
    category: str,
    flags: list[str],
    operator_hint: str | None = None,
) -> tuple[str, list[str]]:
    """Map category + factual signals to S1–S4 using fixed rules."""
    baseline = CATEGORY_META.get(category, CATEGORY_META["other"])["baseline_severity"]
    severity = baseline
    notes = [f"Baseline for {category_label(category).lower()}: {baseline} ({SEVERITY_META[baseline]['label']})"]

    for flag in flags:
        candidate = FLAG_SEVERITY.get(flag)
        if candidate and severity_rank(candidate) > severity_rank(severity):
            severity = candidate
            notes.append(f"Signal “{FLAG_LABELS.get(flag, flag)}” raises severity to {candidate}")

    if operator_hint:
        notes.append(
            f"Operator-supplied severity {operator_hint} used instead of signal-derived {severity}"
        )
        severity = operator_hint

    return severity, notes


def compute_priority(
    *,
    severity: str,
    category: str,
    people_bucket: str,
    people_trapped: bool,
    location_sensitivity: float,
    corroboration_count: int,
    source: str,
    location_label: str,
) -> dict[str, Any]:
    severity_raw = SEVERITY_RAW.get(severity, 0.45)
    category_raw = float(CATEGORY_META.get(category, CATEGORY_META["other"])["impact"])
    people_raw = 1.0 if people_trapped else PEOPLE_RAW.get(people_bucket, 0.3)
    corroboration_raw, corroboration_evidence = corroboration_factor(corroboration_count)
    source_raw = float(SOURCE_META.get(source, {"reliability": 0.55})["reliability"])

    factors: list[dict[str, Any]] = [
        {
            "key": "severity",
            "label": FACTOR_LABELS["severity"],
            "weight": WEIGHTS["severity"],
            "raw": round(severity_raw, 3),
            "points": round(severity_raw * WEIGHTS["severity"] * 100, 1),
            "evidence": f"{severity} — {SEVERITY_META.get(severity, {}).get('label', 'Unknown')}",
        },
        {
            "key": "category_impact",
            "label": FACTOR_LABELS["category_impact"],
            "weight": WEIGHTS["category_impact"],
            "raw": round(category_raw, 3),
            "points": round(category_raw * WEIGHTS["category_impact"] * 100, 1),
            "evidence": category_label(category),
        },
        {
            "key": "people_at_risk",
            "label": FACTOR_LABELS["people_at_risk"],
            "weight": WEIGHTS["people_at_risk"],
            "raw": round(people_raw, 3),
            "points": round(people_raw * WEIGHTS["people_at_risk"] * 100, 1),
            "evidence": "Person reported trapped" if people_trapped else _people_evidence(people_bucket),
        },
        {
            "key": "location_sensitivity",
            "label": FACTOR_LABELS["location_sensitivity"],
            "weight": WEIGHTS["location_sensitivity"],
            "raw": round(location_sensitivity, 3),
            "points": round(location_sensitivity * WEIGHTS["location_sensitivity"] * 100, 1),
            "evidence": location_label or "Location not resolved",
        },
        {
            "key": "corroboration",
            "label": FACTOR_LABELS["corroboration"],
            "weight": WEIGHTS["corroboration"],
            "raw": round(corroboration_raw, 3),
            "points": round(corroboration_raw * WEIGHTS["corroboration"] * 100, 1),
            "evidence": corroboration_evidence,
        },
        {
            "key": "source_reliability",
            "label": FACTOR_LABELS["source_reliability"],
            "weight": WEIGHTS["source_reliability"],
            "raw": round(source_raw, 3),
            "points": round(source_raw * WEIGHTS["source_reliability"] * 100, 1),
            "evidence": SOURCE_META.get(source, {"label": source})["label"],
        },
    ]

    raw_score = sum(factor["points"] for factor in factors)
    modifiers: list[dict[str, Any]] = []

    if severity == Severity.S1 and raw_score < CRITICAL_FLOOR:
        delta = round(CRITICAL_FLOOR - raw_score, 1)
        modifiers.append(
            {
                "key": "critical_floor",
                "label": "Critical-severity floor",
                "points": delta,
                "detail": f"S1 incidents cannot score below {CRITICAL_FLOOR}.",
            }
        )
        raw_score += delta

    score = int(round(min(100.0, max(0.0, raw_score))))
    band = band_for_score(score)

    top = sorted(factors, key=lambda factor: factor["points"], reverse=True)[:2]
    top_text = " and ".join(
        f"{factor['label'].lower()} ({factor['points']} pts)" for factor in top
    )
    explanation = (
        f"Weighted score {score}/100 → {band} ({BAND_META[band]['label']}). "
        f"Largest contributors: {top_text}."
    )
    if modifiers:
        explanation += " A critical-severity floor was applied."

    return {
        "model_version": SCORING_MODEL_VERSION,
        "score": score,
        "band": band,
        "band_label": BAND_META[band]["label"],
        "factors": factors,
        "modifiers": modifiers,
        "explanation": explanation,
    }


def _people_evidence(bucket: str) -> str:
    return {
        "none": "No one reported affected",
        "one_to_three": "1–3 people reported",
        "four_to_ten": "4–10 people reported",
        "more_than_ten": "More than 10 people reported",
        "unknown": "Number affected not stated",
    }.get(bucket, "Number affected not stated")


def compute_confidence(
    *,
    category_confidence: float,
    severity_from_signal: bool,
    severity_from_operator: bool,
    people_explicit: bool,
    location_confidence: float,
    occurrence_time_known: bool,
    report_count: int,
) -> dict[str, Any]:
    severity_raw = 1.0 if severity_from_operator else (0.9 if severity_from_signal else 0.65)
    people_raw = 0.95 if people_explicit else 0.35
    time_raw = 0.9 if occurrence_time_known else 0.65
    corroboration_raw = 0.55 if report_count <= 1 else (0.75 if report_count == 2 else 0.9)

    factors = [
        {
            "key": "category",
            "label": "Category extraction",
            "weight": 0.18,
            "raw": round(category_confidence, 3),
        },
        {
            "key": "severity",
            "label": "Severity evidence",
            "weight": 0.18,
            "raw": round(severity_raw, 3),
        },
        {
            "key": "location",
            "label": "Location resolution",
            "weight": 0.28,
            "raw": round(location_confidence, 3),
        },
        {
            "key": "people",
            "label": "People affected",
            "weight": 0.16,
            "raw": round(people_raw, 3),
        },
        {
            "key": "occurrence_time",
            "label": "Occurrence time",
            "weight": 0.10,
            "raw": round(time_raw, 3),
        },
        {
            "key": "corroboration",
            "label": "Corroboration",
            "weight": 0.10,
            "raw": round(corroboration_raw, 3),
        },
    ]
    score = int(round(sum(factor["weight"] * factor["raw"] for factor in factors) * 100))
    low_fields = [factor["label"] for factor in factors if factor["raw"] < 0.6]
    label = "high" if score >= 80 else ("moderate" if score >= 60 else "low")

    return {
        "score": score,
        "label": label,
        "factors": factors,
        "low_confidence_fields": low_fields,
    }
