"""
Comprehensive tests for the C2-first architecture:
- Operating modes (SYNTHETIC MODE vs LIVE INGESTION MODE)
- Provenance rules (simulated, verified_external, unverified_external)
- Task failure alerts without duplicates
- Malformed payload rejection
- Verification that archived legacy components are not imported by active code
"""

import json
from pathlib import Path
from uuid import uuid4
from fastapi.testclient import TestClient

from api.app import create_app
from api.config import EnvironmentEnum, IngestionSettings
from api.dependencies import reset_event_repository


def _client_with_settings(**kwargs) -> TestClient:
    reset_event_repository()
    settings = IngestionSettings(
        ENVIRONMENT=EnvironmentEnum.TESTING,
        WATCHDOG_AUTO_EVALUATE=False,
        **kwargs,
    )
    return TestClient(create_app(app_settings=settings))


def test_synthetic_mode_enabled_lists_and_runs_c2_scenarios():
    with _client_with_settings(SYNTHETIC_MODE=True) as client:
        mode_res = client.get("/api/v1/c2/mode")
        assert mode_res.status_code == 200
        assert mode_res.json()["synthetic_mode"] is True
        assert mode_res.json()["mode"] == "synthetic"

        sc_res = client.get("/api/v1/c2/scenarios")
        assert sc_res.status_code == 200
        assert len(sc_res.json()["scenarios"]) == 5

        run_res = client.post(
            "/api/v1/c2/scenarios/shell_lifecycle/run",
            params={"campaign_id": "sim-shell-test", "run_id": "run-01", "seed": 7},
        )
        assert run_res.status_code == 200
        assert run_res.json()["is_simulated"] is True
        assert run_res.json()["provenance"] == "simulated"


def test_live_mode_disables_scenarios_and_enforces_provenance():
    sample_path = Path(__file__).resolve().parent.parent / "samples" / "c2_relay_sample.json"
    sample_payload = json.loads(sample_path.read_text(encoding="utf-8"))

    with _client_with_settings(
        SYNTHETIC_MODE=False,
        TRUSTED_C2_SOURCES="trusted-p4-server",
    ) as client:
        mode_res = client.get("/api/v1/c2/mode")
        assert mode_res.status_code == 200
        assert mode_res.json()["synthetic_mode"] is False
        assert mode_res.json()["mode"] == "live"

        # Scenarios endpoint returns empty list and execution is forbidden
        assert client.get("/api/v1/c2/scenarios").json()["scenarios"] == []
        forbid_res = client.post("/api/v1/c2/scenarios/normal_c2_lifecycle/run")
        assert forbid_res.status_code == 403

        # 1. Sample fixture must ALWAYS be classified as simulated even in LIVE MODE
        res_sample = client.post("/api/v1/c2/ingest", json=sample_payload)
        assert res_sample.status_code == 200
        assert res_sample.json()["accepted_count"] == len(sample_payload["events"])

        ov_sample = client.get("/api/v1/analytics/overview?campaign_id=c2-live-campaign-01").json()
        assert ov_sample["provenance_summary"]["simulated"] == len(sample_payload["events"])
        assert ov_sample["provenance_summary"]["verified_external"] == 0

        # 2. External payload from untrusted server -> unverified_external
        unverified_res = client.post(
            "/api/v1/c2/ingest",
            json={
                "kind": "agent_registered",
                "campaign_id": "live-ext-camp",
                "run_id": "run-01",
                "c2_server_id": "unknown-c2",
                "agent_id": "ext-agent-unverified",
                "host_id": "ext-host-1",
                "host_ip": "10.90.1.10",
                "c2_ip": "203.0.113.10",
            },
        )
        assert unverified_res.status_code == 200

        # 3. External payload from trusted server -> verified_external
        verified_res = client.post(
            "/api/v1/c2/ingest",
            json={
                "kind": "agent_registered",
                "campaign_id": "live-ext-camp",
                "run_id": "run-01",
                "c2_server_id": "trusted-p4-server",
                "agent_id": "ext-agent-verified",
                "host_id": "ext-host-2",
                "host_ip": "10.90.1.11",
                "c2_ip": "203.0.113.10",
            },
        )
        assert verified_res.status_code == 200

        entities = client.get("/api/v1/analytics/entities?campaign_id=live-ext-camp").json()
        by_id = {e["entity_id"]: e for e in entities}
        assert by_id["ext-agent-unverified"]["provenance"] == "unverified_external"
        assert by_id["ext-agent-verified"]["provenance"] == "verified_external"


def test_task_failed_generates_single_critical_alert():
    with _client_with_settings(SYNTHETIC_MODE=True) as client:
        camp = "task-fail-camp"
        events = [
            {
                "kind": "agent_registered",
                "campaign_id": camp,
                "run_id": "run-01",
                "agent_id": "agent-f1",
                "host_id": "host-f1",
                "host_ip": "10.1.1.5",
                "c2_ip": "198.51.100.10",
                "is_simulated": True,
            },
            {
                "kind": "task_started",
                "campaign_id": camp,
                "run_id": "run-01",
                "agent_id": "agent-f1",
                "task_id": "task-f1",
                "host_id": "host-f1",
                "host_ip": "10.1.1.5",
                "c2_ip": "198.51.100.10",
                "is_simulated": True,
            },
            {
                "kind": "task_failed",
                "campaign_id": camp,
                "run_id": "run-01",
                "agent_id": "agent-f1",
                "task_id": "task-f1",
                "host_id": "host-f1",
                "host_ip": "10.1.1.5",
                "c2_ip": "198.51.100.10",
                "error_message": "Access denied",
                "is_simulated": True,
            },
        ]
        res = client.post("/api/v1/c2/ingest", json={"events": events})
        assert res.status_code == 200
        assert res.json()["accepted_count"] == 3

        # Duplicate task_failed with new event_id must not duplicate alert
        dup_fail = dict(events[2], event_id=str(uuid4()))
        client.post("/api/v1/c2/ingest", json=dup_fail)

        alerts = client.get(f"/api/v1/analytics/alerts?campaign_id={camp}").json()
        assert alerts["total_historical"] == 1
        assert alerts["historical"][0]["alert_type"] == "task_failed"
        assert alerts["historical"][0]["severity"] == "critical"
        assert "agent-f1" in alerts["historical"][0]["message"]


def test_c2_ingest_rejects_malformed_payloads():
    with _client_with_settings(SYNTHETIC_MODE=True) as client:
        bad_json = client.post("/api/v1/c2/ingest", content="{bad-json", headers={"Content-Type": "application/json"})
        assert bad_json.status_code == 400

        bad_kind = client.post("/api/v1/c2/ingest", json={"kind": "nonexistent_c2_event", "agent_id": "a1"})
        assert bad_kind.status_code == 422


def test_archived_components_are_not_imported_by_active_app():
    root = Path(__file__).resolve().parent.parent
    forbidden_tokens = (
        "zeek_adapter",
        "synthetic.scenarios",
        "synthetic.p4_generator",
        "synthetic.p5_generator",
        "synthetic.p6_generator",
        "synthetic.runner",
        "archive.legacy",
    )
    for folder in ("api", "engine", "adapters", "synthetic", "models"):
        for py_file in (root / folder).rglob("*.py"):
            content = py_file.read_text(encoding="utf-8")
            for token in forbidden_tokens:
                assert token not in content, f"Forbidden legacy reference '{token}' found in {py_file}"
