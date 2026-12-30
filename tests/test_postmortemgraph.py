"""Comprehensive unit and API tests for postmortemgraph."""

from __future__ import annotations

import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from postmortemgraph.actions import evaluate_action_quality
from postmortemgraph.blameless import resolve_blame_finding, scan_blame_language
from postmortemgraph.exporters import export_actions_csv, export_incident_markdown
from postmortemgraph.models import ActionItem
from postmortemgraph.seed import list_seeds
from postmortemgraph.timeline import parse_timeline
from postmortemgraph.whys import build_five_whys, update_why_node


def test_timeline_mixed_timezones_and_unordered_sort() -> None:
    raw = "\n".join(
        [
            "2026-12-28T12:40:00Z @maya: RESOLVED checkout-api 504 rate at 0.0%",
            "[14:06 EET] alertmanager: FIRING CheckoutP95LatencyHigh p95=5400ms",
            "[14:02 EET] deploy-bot: Deployed checkout-api v2.18.4 with DB_POOL_MAX=60",
            "[12:27 UTC] deploy-bot: Rolled back checkout-api to v2.18.3",
        ]
    )
    events, metrics = parse_timeline(raw, incident_date="2026-12-28", default_timezone="UTC")

    assert [e.id for e in events] == ["E01", "E02", "E03", "E04"]
    assert events[0].timestamp_utc == "2026-12-28T12:02:00Z"
    assert events[1].timestamp_utc == "2026-12-28T12:06:00Z"
    assert events[2].timestamp_utc == "2026-12-28T12:27:00Z"
    assert events[3].timestamp_utc == "2026-12-28T12:40:00Z"
    assert metrics.mttd_minutes == 4
    assert metrics.mttm_minutes == 21
    assert metrics.mttr_minutes == 38
    assert metrics.assumed_tz_count == 0


def test_timeline_assumes_default_timezone_and_flags_missing_milestones() -> None:
    raw = "10:00 @dev: Deployed minor config change\n10:05 @dev: Observing weird logs"
    events, metrics = parse_timeline(raw, incident_date="2026-12-20", default_timezone="EET")

    assert len(events) == 2
    assert events[0].tz_assumed is True
    assert events[0].timestamp_utc == "2026-12-20T08:00:00Z"
    assert metrics.assumed_tz_count == 2
    assert metrics.mttd_minutes is None
    assert metrics.mttr_minutes is None
    assert any("DETECTED" in w for w in metrics.warnings)
    assert any("RESOLVED" in w for w in metrics.warnings)


def test_five_whys_links_real_events_and_flags_hypothesis() -> None:
    seed = list_seeds()[0]
    events, _ = parse_timeline(seed.raw_transcript, seed.incident_date, seed.default_timezone)
    whys = build_five_whys(seed.title, seed.service_name, events)
    valid_ids = {ev.id for ev in events}

    assert len(whys) == 6
    for node in whys:
        assert all(eid in valid_ids for eid in node.supporting_event_ids)

    hypotheses = [w for w in whys if w.evidence_status == "HYPOTHESIS_UNVERIFIED"]
    backed = [w for w in whys if w.evidence_status == "EVIDENCE_BACKED"]
    assert len(hypotheses) >= 1
    assert len(backed) >= 4

    # Updating statement to remove hedging and attach evidence flips status to EVIDENCE_BACKED
    hyp = hypotheses[0]
    updated = update_why_node(
        whys,
        events,
        why_id=hyp.id,
        action="UPDATE",
        statement="Verified Postgres active connection logs peaked at 720/720 during deploy.",
        supporting_event_ids=[events[2].id],
    )
    refreshed = next(w for w in updated if w.id == hyp.id)
    assert refreshed.evidence_status == "EVIDENCE_BACKED"
    assert refreshed.hypothesis_reason is None

    # Removing a hypothesis shrinks the tree
    trimmed = update_why_node(updated, events, why_id=hyp.id, action="REMOVE")
    assert len(trimmed) == 5


def test_blame_scanner_and_rewrite_flow() -> None:
    seed = list_seeds()[0]
    events, _ = parse_timeline(seed.raw_transcript, seed.incident_date, seed.default_timezone)
    whys = build_five_whys(seed.title, seed.service_name, events)
    findings = scan_blame_language(events, whys)

    assert len(findings) >= 1
    assert any("forgot" in f.matched_phrase.lower() for f in findings)
    assert findings[0].status == "OPEN"
    assert "max_connections" in findings[0].suggested_rewrite

    updated_findings, _ = resolve_blame_finding(findings, whys, findings[0].id, action="REWRITE")
    assert updated_findings[0].status == "REWRITTEN"


def test_action_quality_and_csv_formula_safety() -> None:
    assert evaluate_action_quality("improve monitoring") is not None
    assert evaluate_action_quality("add alerts") is not None
    assert evaluate_action_quality("Add CI guard verifying replicas * DB_POOL_MAX under 75% max_connections") is None

    csv_text = export_actions_csv(
        [
            ActionItem(
                id="ACT01",
                category="PREVENT",
                title="=cmd|' /C calc'!A0",
                owner_role="+admin",
                priority="P0",
                due_days=7,
                status="OPEN",
                incident_id="inc-test123",
                incident_title="@formula-title",
                incident_severity="SEV1",
            )
        ]
    )
    assert "'=cmd" in csv_text
    assert "'+admin" in csv_text
    assert "'@formula-title" in csv_text


def test_markdown_export_contains_no_em_or_en_dashes() -> None:
    seed = list_seeds()[0]
    events, metrics = parse_timeline(seed.raw_transcript, seed.incident_date, seed.default_timezone)
    whys = build_five_whys(seed.title, seed.service_name, events)
    findings = scan_blame_language(events, whys)

    from postmortemgraph.models import IncidentRecord

    inc = IncidentRecord(
        id="inc-mdtest01",
        workspace_id="ws-test-01",
        title=seed.title,
        severity=seed.severity,
        service_name=seed.service_name,
        status="APPROVED",
        incident_date=seed.incident_date,
        default_timezone="UTC",
        raw_transcript=seed.raw_transcript,
        summary="Checkout latency recovered after rollback.",
        metrics=metrics,
        timeline=events,
        whys=whys,
        blame_findings=findings,
        action_items=[],
        pipeline_log=[],
        reviewer_name="Elena V.",
        approved_at="2026-12-28T14:00:00Z",
        created_at="2026-12-28T13:00:00Z",
        updated_at="2026-12-28T14:00:00Z",
    )
    md = export_incident_markdown(inc)
    assert "\u2014" not in md
    assert "\u2013" not in md
    assert "## 5-Whys causal tree" in md
    assert "MTTD (Time to Detect)" in md


def test_api_end_to_end_with_langgraph_gate_and_workspace_isolation(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    db_file = tmp_path / "test_pmg.db"
    monkeypatch.setenv("SUPABASE_URL", "")
    monkeypatch.setenv("SUPABASE_ANON_KEY", "")
    monkeypatch.setenv("POSTMORTEMGRAPH_SQLITE_PATH", str(db_file))
    monkeypatch.setenv("LLM_API_KEY", "")

    import importlib

    import postmortemgraph.server as server_mod

    importlib.reload(server_mod)
    client = TestClient(server_mod.app)

    headers_a = {"X-Workspace-Id": "team-alpha"}
    headers_b = {"X-Workspace-Id": "team-beta"}

    health_resp = client.get("/health")
    assert health_resp.status_code == 200
    assert health_resp.json()["storage_backend"] == "sqlite"
    assert health_resp.json()["llm_mode"] == "deterministic"

    seeds_resp = client.get("/api/seeds")
    assert seeds_resp.status_code == 200
    seed = seeds_resp.json()[0]

    # Run SSE analyze stream
    stream_resp = client.post(
        "/api/incidents/analyze/stream",
        headers=headers_a,
        json={
            "title": seed["title"],
            "severity": seed["severity"],
            "service_name": seed["service_name"],
            "incident_date": seed["incident_date"],
            "default_timezone": seed["default_timezone"],
            "raw_transcript": seed["raw_transcript"],
        },
    )
    assert stream_resp.status_code == 200
    assert "event: started" in stream_resp.text
    assert "event: step" in stream_resp.text
    assert "event: paused" in stream_resp.text
    assert "event: completed" in stream_resp.text

    list_a = client.get("/api/incidents", headers=headers_a).json()
    assert list_a["total"] == 1
    inc = list_a["items"][0]
    inc_id = inc["id"]
    assert inc["status"] == "AWAITING_REVIEW"

    # Workspace isolation check
    list_b = client.get("/api/incidents", headers=headers_b).json()
    assert list_b["total"] == 0
    assert client.get(f"/api/incidents/{inc_id}", headers=headers_b).status_code == 404

    # Approval blocked while open blame warning exists
    blocked = client.post(
        f"/api/incidents/{inc_id}/review",
        headers=headers_a,
        json={"decision": "APPROVE", "reviewer_name": "Elena V."},
    )
    assert blocked.status_code == 409

    # Resolve all open blame findings
    for bf in inc["blame_findings"]:
        res = client.patch(
            f"/api/incidents/{inc_id}/blame",
            headers=headers_a,
            json={"finding_id": bf["id"], "action": "REWRITE"},
        )
        assert res.status_code == 200

    # Approve via HITL LangGraph resume gate
    approved = client.post(
        f"/api/incidents/{inc_id}/review",
        headers=headers_a,
        json={"decision": "APPROVE", "reviewer_name": "Elena V.", "note": "Verified against RDS logs."},
    )
    assert approved.status_code == 200
    assert approved.json()["status"] == "APPROVED"
    assert approved.json()["reviewer_name"] == "Elena V."

    # Update action status
    action_id = inc["action_items"][0]["id"]
    act_upd = client.patch(
        f"/api/incidents/{inc_id}/actions/{action_id}",
        headers=headers_a,
        json={"status": "DONE", "title": "Add automated CI check comparing replica pool sums to Postgres max_connections"},
    )
    assert act_upd.status_code == 200
    updated_act = next(a for a in act_upd.json()["action_items"] if a["id"] == action_id)
    assert updated_act["status"] == "DONE"
    assert updated_act["quality_warning"] is None

    # Exports
    md_resp = client.get(f"/api/incidents/{inc_id}/export.md", headers=headers_a)
    assert md_resp.status_code == 200
    assert seed["title"] in md_resp.text

    csv_resp = client.get("/api/actions/export.csv", headers=headers_a)
    assert csv_resp.status_code == 200
    assert "Action ID" in csv_resp.text

    # Delete cleanup
    del_resp = client.delete(f"/api/incidents/{inc_id}", headers=headers_a)
    assert del_resp.status_code == 200
    assert del_resp.json()["deleted"] is True
    assert client.get(f"/api/incidents/{inc_id}", headers=headers_a).status_code == 404

    assert os.path.exists(db_file)


def test_regression_why_edit_rescans_blame_and_invalid_tz_rejected(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    db_file = tmp_path / "test_reg.db"
    monkeypatch.setenv("SUPABASE_URL", "")
    monkeypatch.setenv("SUPABASE_ANON_KEY", "")
    monkeypatch.setenv("POSTMORTEMGRAPH_SQLITE_PATH", str(db_file))
    monkeypatch.setenv("LLM_API_KEY", "")

    import importlib

    import postmortemgraph.server as server_mod
    from postmortemgraph.storage import SupabaseStore

    importlib.reload(server_mod)
    client = TestClient(server_mod.app)
    ws = {"X-Workspace-Id": "reg-team-01"}

    # Invalid timezone returns 400
    bad_tz = client.post(
        "/api/incidents/analyze",
        headers=ws,
        json={
            "title": "Bad TZ test",
            "severity": "SEV3",
            "service_name": "api",
            "incident_date": "2026-12-20",
            "default_timezone": "EETT",
            "raw_transcript": "[10:00] @dev: Deployed change\n[10:05] @dev: RESOLVED issue",
        },
    )
    assert bad_tz.status_code == 400

    # Valid run with clean transcript -> no blame findings initially
    created = client.post(
        "/api/incidents/analyze",
        headers=ws,
        json={
            "title": "Clean Incident",
            "severity": "SEV3",
            "service_name": "api",
            "incident_date": "2026-12-20",
            "default_timezone": "UTC",
            "raw_transcript": "[10:00 UTC] deploy-bot: Deployed config update\n[10:05 UTC] alertmanager: FIRING Api5xxHigh\n[10:12 UTC] deploy-bot: RESOLVED api error rate back to normal",
        },
    )
    assert created.status_code == 201
    inc = created.json()
    inc_id = inc["id"]
    assert inc["blame_findings"] == []

    # Introducing blame language into a Why node triggers a new OPEN finding and blocks approval
    why_id = inc["whys"][1]["id"]
    patched = client.patch(
        f"/api/incidents/{inc_id}/whys",
        headers=ws,
        json={
            "why_id": why_id,
            "action": "UPDATE",
            "statement": "Alex forgot to run the staging check before deploy.",
            "supporting_event_ids": [inc["timeline"][0]["id"]],
        },
    )
    assert patched.status_code == 200
    assert any(f["target_type"] == "WHY_NODE" and f["status"] == "OPEN" for f in patched.json()["blame_findings"])

    blocked = client.post(
        f"/api/incidents/{inc_id}/review",
        headers=ws,
        json={"decision": "APPROVE", "reviewer_name": "Lead"},
    )
    assert blocked.status_code == 409

    # Cross-workspace upsert collision is rejected in SQLiteStore
    from postmortemgraph.models import IncidentRecord

    other_ws_rec = IncidentRecord.model_validate({**inc, "workspace_id": "other-ws-99"})
    with pytest.raises(PermissionError):
        server_mod.store.save_incident(other_ws_rec)

    # SupabaseStore fallback limiter enforces limit when RPC is unreachable
    sb = SupabaseStore("https://127.0.0.1:9", "invalid-key")
    assert sb.consume_rate_limit("pmg:test:abc", limit=2, window_seconds=60) is True
    assert sb.consume_rate_limit("pmg:test:abc", limit=2, window_seconds=60) is True
    assert sb.consume_rate_limit("pmg:test:abc", limit=2, window_seconds=60) is False

    # Actions endpoint includes pagination/truncation metadata
    act_resp = client.get("/api/actions", headers=ws)
    assert act_resp.status_code == 200
    assert act_resp.json()["truncated"] is False
    assert act_resp.json()["total_incidents"] == 1

    # Delete evicts thread from MemorySaver
    assert client.delete(f"/api/incidents/{inc_id}", headers=ws).status_code == 200

