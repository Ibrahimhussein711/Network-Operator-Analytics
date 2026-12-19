"""
Tests for Phase 2-9:
- Persistent Campaign Management (Create, List, Rename, Edit, Archive, Zero/Multi Runs)
- Persistent Run Management (Auto-generated unique Run IDs, no reuse, config snapshot, Explorer)
- Run Comparison (Baseline vs Target, reject identical Run, MTTR N/A handling)
- SQLite Legacy Migration (idempotent backfill without deleting/altering existing events)
- Topology Host Deduplication within a Run
"""

from datetime import datetime, timezone
import sqlite3
from uuid import uuid4
from fastapi.testclient import TestClient

from api.app import create_app
from api.config import EnvironmentEnum, IngestionSettings
from api.dependencies import (
    get_event_repository,
    get_lifecycle_tracker,
    get_system_clock,
    get_watchdog_engine,
    reset_event_repository,
)
from api.storage.sqlite import SQLiteEventRepository
from engine.clock import VirtualClock
from engine.watchdog import WatchdogEngine


def _make_client():
    clock = VirtualClock(datetime(2026, 12, 18, 12, 0, 0, tzinfo=timezone.utc))
    reset_event_repository(clock=clock)
    settings = IngestionSettings(
        ENVIRONMENT=EnvironmentEnum.TESTING,
        API_KEY_REQUIRED=False,
        WATCHDOG_AUTO_EVALUATE=False,
        SYNTHETIC_MODE=True,
    )
    app = create_app(app_settings=settings)
    repo = get_event_repository()
    tracker = get_lifecycle_tracker()
    engine = WatchdogEngine(repository=repo, tracker=tracker, clock=clock)
    app.dependency_overrides[get_system_clock] = lambda: clock
    app.dependency_overrides[get_watchdog_engine] = lambda: engine
    return TestClient(app), repo, tracker, engine, clock


def test_campaign_crud_and_archiving():
    client, *_ = _make_client()

    # 1. Create Campaign with zero Runs
    res_c = client.post("/api/v1/campaigns", json={"name": "Red Exercise Alpha", "description": "Initial scope"})
    assert res_c.status_code == 201
    camp = res_c.json()
    cid = camp["campaign_id"]
    assert cid.startswith("camp-")
    assert camp["name"] == "Red Exercise Alpha"
    assert camp["status"] == "ACTIVE"
    assert camp["run_count"] == 0

    # 2. Rename & update description
    res_u = client.patch(f"/api/v1/campaigns/{cid}", json={"name": "Red Exercise Alpha v2", "description": "Updated"})
    assert res_u.status_code == 200
    assert res_u.json()["name"] == "Red Exercise Alpha v2"
    assert res_u.json()["description"] == "Updated"

    # 3. List campaign details
    details = client.get("/api/v1/campaigns/details").json()
    assert any(c["campaign_id"] == cid for c in details)

    # 4. Archive campaign safely (still visible when include_archived=true, hidden when false)
    res_a = client.post(f"/api/v1/campaigns/{cid}/archive")
    assert res_a.status_code == 200
    assert res_a.json()["status"] == "ARCHIVED"
    active_only = client.get("/api/v1/campaigns/details?include_archived=false").json()
    assert all(c["campaign_id"] != cid for c in active_only)


def test_run_auto_unique_ids_no_reuse_and_comparison():
    client, *_ = _make_client()
    cid = client.post("/api/v1/campaigns", json={"name": "Comparison Campaign"}).json()["campaign_id"]

    # Execute Run 01 (clean) and Run 02 (hostile) under the same Campaign
    r_a = client.post(
        "/api/v1/c2/runs/clean/execute",
        params={"campaign_id": cid, "run_name": "Clean Run", "seed": 42},
    ).json()
    r_b = client.post(
        "/api/v1/c2/runs/hostile/execute",
        params={"campaign_id": cid, "run_name": "Hostile Run", "seed": 42},
    ).json()

    assert r_a["run_id"] == "run-01"
    assert r_b["run_id"] == "run-02"
    assert r_a["final_outcome"] == "SUCCESS"
    assert r_b["final_outcome"] == "HOSTILE / ALERTS_DETECTED"

    # Prevent accidental Run ID reuse when run already has events
    reuse_res = client.post(
        "/api/v1/c2/runs/clean/execute",
        params={"campaign_id": cid, "run_id": r_a["run_id"]},
    )
    assert reuse_res.status_code == 409

    # Run Explorer lists both runs and supports detail inspection
    runs_list = client.get("/api/v1/runs", params={"campaign_id": cid}).json()
    assert len(runs_list) == 2
    detail_a = client.get(f"/api/v1/runs/{r_a['run_id']}", params={"campaign_id": cid}).json()
    assert detail_a["run"]["config_snapshot"]["profile"] == "clean"
    assert len(detail_a["events"]) >= 20

    # Reject comparing a Run with itself
    same_cmp = client.get(
        f"/api/v1/analytics/campaigns/{cid}/compare",
        params={"run_a": r_a["run_id"], "run_b": r_a["run_id"]},
    )
    assert same_cmp.status_code == 400

    # Valid comparison between Run 01 (clean) and Run 02 (hostile)
    cmp_res = client.get(
        f"/api/v1/analytics/campaigns/{cid}/compare",
        params={"run_a": r_a["run_id"], "run_b": r_b["run_id"]},
    )
    assert cmp_res.status_code == 200
    cmp_data = cmp_res.json()
    assert cmp_data["run_a"]["tasks_completed"] == 9
    assert cmp_data["run_b"]["tasks_failed"] == 4
    assert cmp_data["run_a"]["mean_time_to_recovery_sec"] is None
    assert "N/A" in cmp_data["run_a"]["mttr_note"]


def test_sqlite_legacy_migration_preserves_existing_events(tmp_path):
    db_file = str(tmp_path / "legacy.db")

    # Create a legacy-only SQLite DB containing only the old 'events' table with 1 row
    conn = sqlite3.connect(db_file)
    conn.execute(
        """
        CREATE TABLE events (
            event_id TEXT PRIMARY KEY,
            campaign_id TEXT NOT NULL,
            run_id TEXT NOT NULL,
            source TEXT NOT NULL,
            event_type TEXT NOT NULL,
            entity_id TEXT NOT NULL,
            ts TEXT NOT NULL,
            received_at TEXT,
            payload_hash TEXT NOT NULL,
            payload_json TEXT NOT NULL
        );
        """
    )
    ev_id = str(uuid4())
    conn.execute(
        "INSERT INTO events VALUES (?, 'legacy-camp', 'run-01', 'p4_c2', 'agent_registered', 'ag-leg', '2026-01-01T00:00:00Z', '2026-01-01T00:00:00Z', 'hash1', '{}');",
        (ev_id,),
    )
    conn.commit()
    conn.close()

    # Opening SQLiteEventRepository must idempotently migrate campaigns & runs without deleting events
    repo = SQLiteEventRepository(db_path=db_file)
    assert repo.count() == 1
    camp = repo.get_campaign("legacy-camp")
    assert camp is not None and camp.is_legacy is True
    run = repo.get_run("run-01", campaign_id="legacy-camp")
    assert run is not None and run.is_legacy is True and run.final_outcome == "LEGACY"
    repo.close()


def test_topology_deduplicates_hosts_with_same_ip_in_single_run():
    client, *_ = _make_client()
    cid = client.post("/api/v1/campaigns", json={"name": "Topo Dedup"}).json()["campaign_id"]
    run_id = "run-topo-1"

    # Two different agents on the same IP (even with slightly different host_ids) in one Run
    client.post(
        "/api/v1/c2/ingest",
        json={
            "events": [
                {
                    "kind": "agent_registered",
                    "campaign_id": cid,
                    "run_id": run_id,
                    "agent_id": "ag-1",
                    "host_id": "host-alias-a",
                    "host_ip": "10.77.0.5",
                    "is_simulated": True,
                },
                {
                    "kind": "agent_registered",
                    "campaign_id": cid,
                    "run_id": run_id,
                    "agent_id": "ag-2",
                    "host_id": "host-alias-b",
                    "host_ip": "10.77.0.5",
                    "is_simulated": True,
                },
            ]
        },
    )
    topo = client.get("/api/v1/analytics/topology", params={"campaign_id": cid, "run_id": run_id}).json()
    assert topo["summary"]["total_hosts"] == 1
    assert topo["summary"]["total_entities"] == 2


def test_campaign_export_import_and_demo_reset():
    client = _make_client()[0]
    with client:
        c = client.post("/api/v1/campaigns", json={"name": "Exportable Campaign"}).json()
        cid = c["campaign_id"]
        client.post(f"/api/v1/c2/runs/clean/execute?campaign_id={cid}&run_id=run-01&seed=42")

        exp = client.get(f"/api/v1/campaigns/{cid}/export")
        assert exp.status_code == 200
        bundle = exp.json()
        assert bundle["campaign"]["campaign_id"] == cid
        assert len(bundle["runs"]) >= 1
        assert len(bundle["events"]) > 0

        reset_res = client.post("/api/v1/c2/reset")
        assert reset_res.status_code == 200
        assert client.get("/api/v1/campaigns").json() == []

        imp = client.post("/api/v1/campaigns/import", json=bundle)
        assert imp.status_code == 201
        assert imp.json()["campaign_id"] == cid
        assert imp.json()["events_accepted"] == len(bundle["events"])
