from __future__ import annotations

from app.domain.prioritization import (
    CORROBORATION_RAW_MANY,
    SCORING_MODEL_VERSION,
    WEIGHTS,
    compute_confidence,
    compute_priority,
    decide_severity,
)
from app.domain.taxonomy import Severity, band_for_score


def _score(**overrides):
    values = dict(
        severity=Severity.S2,
        category="collision",
        people_bucket="one_to_three",
        people_trapped=False,
        location_sensitivity=0.9,
        corroboration_count=1,
        source="operator",
        location_label="Shibuya Scramble Crossing",
    )
    values.update(overrides)
    return compute_priority(**values)


def test_weights_sum_to_one():
    assert abs(sum(WEIGHTS.values()) - 1.0) < 1e-9


def test_severity_escalates_from_signals():
    severity, notes = decide_severity("collision", ["injury", "trapped"])
    assert severity == Severity.S1
    assert any("trapped" in note.lower() for note in notes)


def test_operator_severity_hint_wins_but_is_audited():
    severity, notes = decide_severity("collision", ["trapped"], operator_hint=Severity.S3)
    assert severity == Severity.S3
    assert any("Operator-supplied" in note for note in notes)


def test_priority_is_deterministic_and_banded():
    first = _score()
    second = _score()
    assert first == second
    assert first["model_version"] == SCORING_MODEL_VERSION
    assert first["band"] == band_for_score(first["score"])
    assert 0 <= first["score"] <= 100
    assert len(first["factors"]) == 6


def test_critical_severity_floor_applies():
    result = _score(
        severity=Severity.S1,
        category="congestion",
        people_bucket="none",
        location_sensitivity=0.2,
        source="crowd",
    )
    assert result["score"] >= 80
    assert result["band"] == "P1"
    assert any(modifier["key"] == "critical_floor" for modifier in result["modifiers"])
    assert "critical-severity floor" in result["explanation"].lower()


def test_more_corroboration_increases_score():
    single = _score(corroboration_count=1)
    triple = _score(corroboration_count=3)
    assert triple["score"] > single["score"]
    assert CORROBORATION_RAW_MANY == 1.0


def test_unknown_location_reduces_confidence():
    good = compute_confidence(
        category_confidence=0.9,
        severity_from_signal=True,
        severity_from_operator=False,
        people_explicit=True,
        location_confidence=0.95,
        occurrence_time_known=True,
        report_count=2,
    )
    poor = compute_confidence(
        category_confidence=0.9,
        severity_from_signal=True,
        severity_from_operator=False,
        people_explicit=True,
        location_confidence=0.2,
        occurrence_time_known=True,
        report_count=2,
    )
    assert good["score"] > poor["score"]
    assert "Location resolution" in poor["low_confidence_fields"]
