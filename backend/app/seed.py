"""Demo data for the SafeSignal AI pilot.

Run from the backend directory:

    python -m app.seed --reset
"""

from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .db import get_engine, get_session_factory, init_db
from .domain.pipeline import IngestInput, ingest_alert
from .domain.workflow import (
    acknowledge_incident,
    generate_and_store_brief,
    resolve_incident,
    start_response,
    update_checklist_item,
)
from .models import Base, Incident, utcnow

SCENARIOS: list[dict] = [
    {
        "key": "collision-trapped",
        "text": (
            "Two-car collision on GE Road near Raipur Junction. One driver is trapped and bleeding. "
            "The eastbound lane is fully blocked and traffic is backing up."
        ),
        "source": "operator",
        "reporter": "R. Deshmukh",
        "location_text": "GE Road near Raipur Junction",
        "minutes_ago": 12,
        "people_hint": 2,
        "actions": ["acknowledge", "start_response", "brief", "checklist_done"],
    },
    {
        "key": "smoke-station",
        "text": (
            "CCTV cam 12 reports thick smoke coming from a ventilation shaft at Raipur Junction. "
            "Staff are moving passengers toward Ghadi Chowk. No injuries reported."
        ),
        "source": "cctv",
        "reporter": "CCTV cam 12",
        "location_text": "Raipur Junction",
        "minutes_ago": 6,
        "actions": ["acknowledge", "brief"],
    },
    {
        "key": "medical-collapse",
        "text": (
            "Operator reports a person collapsed near the Telibandha Lake promenade. "
            "The person is conscious but pale and complaining of chest pain."
        ),
        "source": "operator",
        "reporter": "M. Fernandes",
        "location_text": "Telibandha Lake",
        "minutes_ago": 24,
    },
    {
        "key": "flood-underpass",
        "text": (
            "Water sensor SH-04 reports 20 cm of standing water at the Katora Talab underpass. "
            "The pedestrian route is impassable and water is still rising."
        ),
        "source": "sensor",
        "reporter": "Sensor SH-04",
        "location_text": "Katora Talab",
        "minutes_ago": 38,
    },
    {
        "key": "fuel-spill",
        "text": (
            "Fuel spill from a stalled delivery truck on Station Road near Raipur Junction. "
            "About 20 litres on the road; a clean-up crew has been requested by the driver."
        ),
        "source": "operator",
        "reporter": "T. Sheikh",
        "location_text": "Station Road near Raipur Junction",
        "minutes_ago": 52,
        "people_hint": 0,
    },
    {
        "key": "signal-failure",
        "text": (
            "Signal failure at the GE Road / Jail Road junction. Traffic lights are dark in all "
            "directions and officers are directing traffic manually."
        ),
        "source": "sensor",
        "reporter": "Signal monitor",
        "location_text": "GE Road",
        "minutes_ago": 70,
    },
    {
        "key": "suspicious-bag",
        "text": (
            "Suspicious unattended bag reported near the ticket gates at Raipur Junction. "
            "The area has been cordoned off as a precaution; no threat confirmed."
        ),
        "source": "crowd",
        "reporter": "Station security",
        "location_text": "Raipur Junction",
        "minutes_ago": 88,
    },
    {
        "key": "congestion",
        "text": (
            "Heavy traffic queue on GE Road eastbound after an earlier lane closure. "
            "Buses are delayed by about 15 minutes."
        ),
        "source": "operator",
        "reporter": "Traffic desk",
        "location_text": "GE Road",
        "minutes_ago": 18,
    },
    {
        "key": "resolved-collision",
        "text": (
            "Minor collision between two cars at Pandri. No injuries; both vehicles have "
            "been moved to the side of the road."
        ),
        "source": "operator",
        "reporter": "S. More",
        "location_text": "Pandri",
        "minutes_ago": 180,
        "actions": ["resolve"],
    },
    {
        "key": "collision-pedestrian",
        "text": (
            "Car crash at Ghadi Chowk involving a taxi and a pedestrian. "
            "The pedestrian is injured and the south lane is blocked."
        ),
        "source": "operator",
        "reporter": "R. Kadam",
        "location_text": "Ghadi Chowk",
        "minutes_ago": 60,
    },
    {
        "key": "collision-pedestrian-cctv",
        "text": (
            "Collision involving a taxi and a pedestrian at Ghadi Chowk. "
            "One person injured. South lane blocked."
        ),
        "source": "cctv",
        "reporter": "CCTV cam 3",
        "location_text": "Ghadi Chowk",
        "minutes_ago": 14,
    },
    {
        "key": "signal-damage",
        "text": (
            "Traffic signal control box damaged at the Jail Road junction. "
            "Signals are operating on flashing amber and officers are managing the junction."
        ),
        "source": "operator",
        "reporter": "M. Ansari",
        "location_text": "Jail Road",
        "minutes_ago": 60,
        "lat": 21.2440,
        "lon": 81.6320,
    },
    {
        "key": "signal-damage-report",
        "text": (
            "Signal cabinet damaged at Jail Road; lights are flashing amber and officers are "
            "directing traffic by hand."
        ),
        "source": "operator",
        "reporter": "N. Pillai",
        "location_text": "Jail Road",
        "minutes_ago": 30,
    },
    {
        "key": "scooter-collision",
        "text": (
            "A scooter and a pedestrian collided near the ticket counter at Gole Bazaar. "
            "One person fell and has a leg injury; part of the footpath is blocked."
        ),
        "source": "operator",
        "reporter": "H. Qureshi",
        "location_text": "Gole Bazaar",
        "minutes_ago": 33,
        "people_hint": 1,
    },
    {
        "key": "gas-leak-approximate",
        "text": (
            "Reports of a strong gas leak near the north side of the district. "
            "Exact address is unclear; the caller could not identify a landmark."
        ),
        "source": "crowd",
        "reporter": "Anonymous caller",
        "location_text": "north side of the district",
        "minutes_ago": 45,
    },
]


def _backdate(session: Session, incident: Incident, minutes_ago: int, now: datetime) -> None:
    target = now - timedelta(minutes=minutes_ago)
    created = incident.created_at
    if created.tzinfo is None:
        created = created.replace(tzinfo=timezone.utc)
    offset = target - created

    incident.created_at = target
    incident.reported_at = target
    if incident.occurred_at is None:
        incident.occurred_at = target
    for report in incident.reports:
        report.received_at = report.received_at + offset
    for event in incident.events:
        event.created_at = event.created_at + offset
    incident.updated_at = target


def seed_demo(session: Session) -> list[Incident]:
    now = datetime.now(timezone.utc)
    created: list[Incident] = []
    by_key: dict[str, Incident] = {}

    for scenario in SCENARIOS:
        outcome = ingest_alert(
            session,
            IngestInput(
                text=scenario["text"],
                source=scenario["source"],
                reporter=scenario.get("reporter"),
                location_text=scenario.get("location_text"),
                lat=scenario.get("lat"),
                lon=scenario.get("lon"),
                occurred_at=now - timedelta(minutes=scenario["minutes_ago"]),
                people_hint=scenario.get("people_hint"),
                client_ref=f"seed-{scenario['key']}",
                actor="Seed script",
                actor_kind="system",
            ),
        )
        incident = outcome.incident
        _backdate(session, incident, scenario["minutes_ago"], now)
        by_key[scenario["key"]] = incident
        created.append(incident)
        session.flush()

    primary = by_key["collision-trapped"]
    acknowledge_incident(session, primary, "K. Sato", "Acknowledged from control room.")
    start_response(session, primary, "K. Sato", "Traffic unit en route; medical support requested through normal channel.")
    generate_and_store_brief(session, primary, "K. Sato")
    session.flush()
    session.refresh(primary)
    if primary.checklist:
        first = primary.checklist[0]
        update_checklist_item(session, primary, first.id, status="approved", actor="K. Sato")
        update_checklist_item(session, primary, first.id, status="done", actor="K. Sato")

    smoke = by_key["smoke-station"]
    acknowledge_incident(session, smoke, "Control room", "Acknowledged; station manager contacted.")
    generate_and_store_brief(session, smoke, "Control room")

    resolved = by_key["resolved-collision"]
    resolve_incident(
        session,
        resolved,
        code="resolved_on_scene",
        note="Both vehicles moved to the shoulder; no injuries; lane reopened.",
        actor="S. Mori",
    )

    session.commit()
    return created


def seed_if_empty(session: Session) -> int:
    existing = session.scalar(select(func.count(Incident.id))) or 0
    if existing:
        return 0
    incidents = seed_demo(session)
    return len({incident.id for incident in incidents})


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed SafeSignal AI demo data")
    parser.add_argument("--reset", action="store_true", help="Drop all tables before seeding")
    args = parser.parse_args()

    if args.reset:
        Base.metadata.drop_all(bind=get_engine())
    init_db()

    with get_session_factory()() as session:
        count = seed_if_empty(session)
    if count:
        print(f"Seeded {count} incident records.")
    else:
        print("Database already contains incidents; nothing seeded. Use --reset to replace the demo data.")


if __name__ == "__main__":
    main()
