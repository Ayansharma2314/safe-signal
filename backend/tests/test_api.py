from __future__ import annotations

from datetime import datetime, timedelta, timezone

HEADERS = {"X-Operator": "Test operator"}


def _ingest(client, **overrides):
    payload = {
        "text": (
            "Two-car collision at Shibuya Scramble Crossing. One driver is trapped and bleeding. "
            "The eastbound lane is blocked."
        ),
        "source": "operator",
        "reporter": "Test reporter",
        "location_text": "Shibuya Scramble Crossing",
        "people_hint": 2,
    }
    payload.update(overrides)
    response = client.post("/api/alerts", json=payload, headers=HEADERS)
    assert response.status_code == 200, response.text
    return response.json()


def test_health_config_and_docs_expose_safety_boundaries(client):
    health = client.get("/api/health")
    assert health.status_code == 200
    health_body = health.json()
    assert health_body["status"] == "ok"
    assert health_body["database"] == "ok"
    assert health_body["autonomous_dispatch_enabled"] is False
    assert health_body["traffic_control_enabled"] is False

    config = client.get("/api/config").json()
    assert config["guarantees"] == {
        "autonomous_dispatch_enabled": False,
        "traffic_control_enabled": False,
        "llm_can_set_priority": False,
        "human_review_required": True,
    }
    assert config["scoring"]["model_version"] == "1.0.0"
    assert len(config["scoring"]["weights"]) == 6
    assert abs(sum(item["weight"] for item in config["scoring"]["weights"]) - 1.0) < 1e-9

    root = client.get("/").json()
    assert "No autonomous dispatch" in root["notice"]
    assert client.get("/api/openapi.json").status_code == 200
    assert client.get("/api/docs").status_code == 200


def test_alert_ingest_produces_audited_deterministic_triage(client):
    ingest = _ingest(
        client,
        text=(
            "Two-car collision on Meiji-dori near Shibuya Station. One driver is trapped and "
            "bleeding. The eastbound lane is blocked."
        ),
        client_ref="api-test-collision",
    )

    assert ingest["created"] is True
    assert ingest["idempotent_replay"] is False
    incident = ingest["incident"]
    assert incident["ref"].startswith("SS-")
    assert incident["category"] == "collision"
    assert incident["severity"] == "S1"
    assert incident["status"] == "new"
    assert incident["priority"]["band"] == "P1"
    assert 0 <= incident["priority"]["score"] <= 100
    assert incident["priority"]["model_version"] == "1.0.0"
    assert len(incident["score_breakdown"]["factors"]) == 6
    assert incident["location"]["lat"] is not None
    assert incident["location"]["lon"] is not None
    assert incident["people"]["count"] == 2
    assert incident["detail_loaded"] is True

    actions = {event["action"] for event in incident["audit"]}
    assert {"alert.received", "triage.completed"} <= actions
    assert ingest["triage"]["extraction_method"] == "rules"
    assert ingest["triage"]["llm_fallback"] is False

    listed = client.get("/api/incidents?status=all").json()
    assert listed["total"] == 1
    assert listed["items"][0]["ref"] == incident["ref"]

    map_data = client.get("/api/map/incidents").json()
    assert [point["ref"] for point in map_data["points"]] == [incident["ref"]]

    summary = client.get("/api/dashboard/summary").json()
    assert summary["active_count"] == 1
    assert summary["unacknowledged"] == 1
    assert summary["p1_count"] == 1
    assert summary["briefs_ready"] == 0


def test_alert_validation_and_not_found_errors(client):
    too_short = client.post(
        "/api/alerts",
        json={"text": "short", "source": "operator"},
        headers=HEADERS,
    )
    assert too_short.status_code == 422

    partial_coordinates = client.post(
        "/api/alerts",
        json={
            "text": "A collision with debris on the road near Shibuya Station.",
            "source": "operator",
            "lat": 35.658,
        },
        headers=HEADERS,
    )
    assert partial_coordinates.status_code == 422

    unknown_source = client.post(
        "/api/alerts",
        json={"text": "A collision with debris on the road near Shibuya Station.", "source": "twitter"},
        headers=HEADERS,
    )
    assert unknown_source.status_code == 422

    assert client.get("/api/incidents/SS-2026-9999").status_code == 404


def test_client_reference_is_idempotent_per_source(client):
    first = _ingest(
        client,
        source="sensor",
        reporter="Sensor SH-04",
        text="Water sensor reports 20 cm of standing water at the Miyashita Park underpass.",
        location_text="Miyashita Park",
        client_ref="sensor-delivery-42",
    )
    second = _ingest(
        client,
        source="sensor",
        reporter="Sensor SH-04",
        text="Water sensor reports 20 cm of standing water at the Miyashita Park underpass.",
        location_text="Miyashita Park",
        client_ref="sensor-delivery-42",
    )

    assert first["created"] is True
    assert second["created"] is False
    assert second["idempotent_replay"] is True
    assert second["incident"]["id"] == first["incident"]["id"]
    assert second["incident"]["report_count"] == 1
    assert any("Duplicate IoT delivery" in warning for warning in second["warnings"])


def test_operator_workflow_brief_override_and_audit_trail(client):
    created = _ingest(client, client_ref="workflow-source")
    ref = created["incident"]["ref"]

    acknowledged = client.post(
        f"/api/incidents/{ref}/status",
        json={"status": "acknowledged", "note": "Acknowledged by control room."},
        headers=HEADERS,
    )
    assert acknowledged.status_code == 200
    assert acknowledged.json()["incident"]["status"] == "acknowledged"

    in_progress = client.post(
        f"/api/incidents/{ref}/status",
        json={"status": "in_progress", "note": "Traffic unit asked to attend."},
        headers=HEADERS,
    )
    assert in_progress.status_code == 200
    assert in_progress.json()["incident"]["status"] == "in_progress"

    brief = client.post(f"/api/incidents/{ref}/brief", headers=HEADERS)
    assert brief.status_code == 200, brief.text
    brief_incident = brief.json()["incident"]
    assert brief_incident["has_brief"] is True
    assert brief_incident["ai_brief"]["source"] == "template"
    assert brief_incident["ai_brief"]["review_state"] == "draft"
    assert "Not a dispatch order" in brief_incident["ai_brief"]["disclaimer"]
    checklist = brief_incident["checklist"]
    assert len(checklist) >= 5
    assert all(item["status"] == "suggested" for item in checklist)

    summary = client.get("/api/dashboard/summary").json()
    assert summary["briefs_ready"] == 1

    first_item = checklist[0]
    done_too_early = client.patch(
        f"/api/incidents/{ref}/checklist/{first_item['id']}",
        json={"status": "done"},
        headers=HEADERS,
    )
    assert done_too_early.status_code == 400

    approved = client.patch(
        f"/api/incidents/{ref}/checklist/{first_item['id']}",
        json={"status": "approved"},
        headers=HEADERS,
    )
    assert approved.status_code == 200
    assert next(
        item for item in approved.json()["incident"]["checklist"] if item["id"] == first_item["id"]
    )["status"] == "approved"

    completed = client.patch(
        f"/api/incidents/{ref}/checklist/{first_item['id']}",
        json={"status": "done"},
        headers=HEADERS,
    )
    assert completed.status_code == 200
    completed_item = next(
        item for item in completed.json()["incident"]["checklist"] if item["id"] == first_item["id"]
    )
    assert completed_item["status"] == "done"
    assert completed_item["completed_at"] is not None

    added = client.post(
        f"/api/incidents/{ref}/checklist",
        json={"label": "Call the site supervisor", "detail": "Confirm access is open."},
        headers=HEADERS,
    )
    assert added.status_code == 200
    added_item = next(
        item for item in added.json()["incident"]["checklist"] if item["label"] == "Call the site supervisor"
    )
    assert added_item["source"] == "operator"
    assert added_item["status"] == "approved"

    override = client.post(
        f"/api/incidents/{ref}/priority-override",
        json={"band": "P4", "reason": "Operator confirmed this is a minor lane obstruction."},
        headers=HEADERS,
    )
    assert override.status_code == 200
    override_incident = override.json()["incident"]
    assert override_incident["priority"]["overridden"] is True
    assert override_incident["priority"]["effective_band"] == "P4"
    assert override_incident["priority"]["band"] == "P1"

    cleared = client.delete(f"/api/incidents/{ref}/priority-override", headers=HEADERS)
    assert cleared.status_code == 200
    assert cleared.json()["incident"]["priority"]["overridden"] is False
    assert cleared.json()["incident"]["priority"]["effective_band"] == "P1"

    resolved = client.post(
        f"/api/incidents/{ref}/resolve",
        json={"code": "resolved_on_scene", "note": "Lane cleared and vehicles moved."},
        headers=HEADERS,
    )
    assert resolved.status_code == 200
    assert resolved.json()["incident"]["status"] == "resolved"
    assert resolved.json()["incident"]["resolution"]["code"] == "resolved_on_scene"

    cannot_restart = client.post(
        f"/api/incidents/{ref}/status",
        json={"status": "in_progress"},
        headers=HEADERS,
    )
    assert cannot_restart.status_code == 400

    reopened = client.post(
        f"/api/incidents/{ref}/reopen",
        json={"note": "Debris reported again after reopening."},
        headers=HEADERS,
    )
    assert reopened.status_code == 200
    assert reopened.json()["incident"]["status"] == "in_progress"
    assert reopened.json()["incident"]["resolution"] is None

    audit = client.get(f"/api/incidents/{ref}/audit").json()
    actions = [event["action"] for event in audit["items"]]
    assert actions.count("incident.acknowledged") == 1
    assert "incident.in_progress" in actions
    assert "brief.generated" in actions
    assert "checklist.approved" in actions
    assert "checklist.done" in actions
    assert "priority.overridden" in actions
    assert "priority.override_cleared" in actions
    assert "incident.resolved" in actions
    assert "incident.reopened" in actions
    operator_actions = {
        "incident.acknowledged",
        "incident.in_progress",
        "incident.resolved",
        "incident.reopened",
        "brief.generated",
        "checklist.approved",
        "checklist.done",
        "checklist.added",
        "priority.overridden",
        "priority.override_cleared",
    }
    operator_events = [event for event in audit["items"] if event["action"] in operator_actions]
    assert len(operator_events) == len(operator_actions)
    assert all(event["actor"] == "Test operator" for event in operator_events)


def test_duplicate_suggestion_can_be_merged(client):
    occurred_at = datetime.now(timezone.utc) - timedelta(minutes=20)
    first = _ingest(
        client,
        text="Two-car collision at Shibuya Scramble Crossing; eastbound lane blocked by debris.",
        location_text="Shibuya Scramble Crossing",
        occurred_at=occurred_at.isoformat(),
        client_ref="duplicate-a",
    )
    second = _ingest(
        client,
        text="Vehicle crash near Shibuya Scramble Crossing, one lane blocked. Fire crew requested.",
        location_text="Shibuya Scramble Crossing",
        source="cctv",
        client_ref="duplicate-b",
    )

    assert second["auto_linked"] is False
    assert second["duplicate"] is not None
    assert 0.62 <= second["duplicate"]["score"] < 0.86

    second_detail = client.get(f"/api/incidents/{second['incident']['ref']}").json()["incident"]
    links = second_detail["duplicate_links"]
    assert len(links) == 1
    link = links[0]
    assert link["status"] == "suggested"
    assert link["other"]["ref"] == first["incident"]["ref"]

    merged = client.post(
        f"/api/incidents/{second['incident']['ref']}/duplicates/{link['id']}/accept",
        headers=HEADERS,
    )
    assert merged.status_code == 200, merged.text
    decision = merged.json()
    assert decision["decision"] == "accepted"
    assert decision["merged_into"] == first["incident"]["ref"]
    assert decision["incident"]["id"] == first["incident"]["id"]
    assert decision["incident"]["corroboration_count"] == 2
    assert decision["incident"]["report_count"] == 2

    source_detail = client.get(f"/api/incidents/{second['incident']['ref']}").json()["incident"]
    assert source_detail["status"] == "merged"
    assert source_detail["merged_into"]["ref"] == first["incident"]["ref"]


def test_duplicate_suggestion_can_be_rejected(client):
    occurred_at = datetime.now(timezone.utc) - timedelta(minutes=20)
    first = _ingest(
        client,
        text="Two-car collision at Shibuya Scramble Crossing; eastbound lane blocked by debris.",
        location_text="Shibuya Scramble Crossing",
        occurred_at=occurred_at.isoformat(),
        client_ref="duplicate-reject-a",
    )
    second = _ingest(
        client,
        text="Vehicle crash near Shibuya Scramble Crossing, one lane blocked. Fire crew requested.",
        location_text="Shibuya Scramble Crossing",
        source="cctv",
        client_ref="duplicate-reject-b",
    )
    detail = client.get(f"/api/incidents/{second['incident']['ref']}").json()["incident"]
    link = detail["duplicate_links"][0]

    rejected = client.post(
        f"/api/incidents/{second['incident']['ref']}/duplicates/{link['id']}/reject",
        headers=HEADERS,
    )
    assert rejected.status_code == 200
    rejected_incident = rejected.json()["incident"]
    assert rejected.json()["decision"] == "rejected"
    assert rejected_incident["status"] == "new"
    assert rejected_incident["duplicate_links"][0]["status"] == "rejected"

    first_detail = client.get(f"/api/incidents/{first['incident']['ref']}").json()["incident"]
    assert first_detail["status"] == "new"
    assert first_detail["corroboration_count"] == 1
