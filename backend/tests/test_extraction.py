from __future__ import annotations

from datetime import datetime, timezone

from app.domain.extraction import extract_rules, merge_llm_output
from app.domain.geo import resolve_location


def test_category_and_signals_from_rules():
    extraction = extract_rules(
        "Two-car collision at Shibuya Station. One driver is trapped and bleeding. "
        "The eastbound lane is blocked."
    )
    assert extraction.category == "collision"
    assert {"trapped", "injury", "blocked"} <= set(extraction.flag_keys())
    assert extraction.trapped is True
    assert extraction.injuries_reported is True
    assert extraction.people_bucket in ("unknown", "one_to_three")


def test_negated_injury_is_not_a_signal():
    extraction = extract_rules("Smoke at Shibuya Station. No injuries reported; staff are evacuating the platform.")
    assert "injury" not in extraction.flag_keys()
    assert extraction.people_bucket == "none"
    assert extraction.category == "fire"


def test_person_collapsed_is_medical_not_structural_damage():
    extraction = extract_rules("A person collapsed near Hachiko Square and is complaining of chest pain.")
    assert extraction.category == "medical"
    assert "structural_damage" not in extraction.flag_keys()


def test_japanese_alert_is_extracted():
    extraction = extract_rules(
        "渋谷駅前で自転車と歩行者の接触事故。1人が転倒し、意識はあるが足を負傷している。"
    )
    assert extraction.category == "collision"
    assert "injury" in extraction.flag_keys()
    assert extraction.people_bucket == "one_to_three"


def test_word_number_people_count():
    extraction = extract_rules("A crash near Shibuya Crossing left two people injured.")
    assert extraction.people_count == 2
    assert extraction.people_bucket == "one_to_three"


def test_relative_time_is_parsed():
    now = datetime(2026, 10, 28, 12, 0, tzinfo=timezone.utc)
    extraction = extract_rules("A crash occurred 15 minutes ago near Ebisu Station.", now=now)
    assert extraction.occurred_at is not None
    assert int((now - extraction.occurred_at).total_seconds()) == 900


def test_llm_can_add_category_but_unknown_flags_are_dropped():
    rules = extract_rules("An incident near Shibuya Station.")
    merged = merge_llm_output(
        rules,
        {
            "title": "Platform incident",
            "category": "medical",
            "location_text": "Shibuya Station",
            "signals": [
                {"flag": "injury", "evidence": "person holding their arm"},
                {"flag": "made_up_flag", "evidence": "should be ignored"},
            ],
            "people": {"count": 4, "bucket": "four_to_ten", "trapped": False},
        },
        model="test-model",
        latency_ms=12,
    )
    assert merged.method == "llm"
    assert merged.category == "medical"
    assert "injury" in merged.flag_keys()
    assert "made_up_flag" not in merged.flag_keys()
    assert merged.people_bucket == "four_to_ten"


def test_earliest_landmark_wins_for_location_context():
    resolution = resolve_location("Meiji-dori near Shibuya Station")
    assert resolution.label == "Meiji-dori"
    assert resolution.precision == "landmark"


def test_unknown_location_is_explicitly_approximate():
    resolution = resolve_location("somewhere on the north side")
    assert resolution.precision == "approximate"
    assert resolution.confidence <= 0.3
    assert "centroid" in " ".join(resolution.notes).lower() or "approximate" in resolution.label.lower()


def test_explicit_coordinates_resolve_to_landmark():
    resolution = resolve_location("Aoyama-dori", lat=35.6625, lon=139.7090)
    assert resolution.precision == "exact"
    assert resolution.label == "Aoyama-dori"
