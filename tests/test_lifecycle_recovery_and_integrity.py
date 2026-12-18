"""
Comprehensive Regression Test Suite for Phase A (Lifecycle & Recovery),
Phase B (Data Integrity & Ordering), and Realistic Agent Lifecycle.
"""

from datetime import datetime, timedelta, timezone
import threading
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from adapters.c2_adapter import c2_payload_to_events
from adapters.normalizer import NormalizationError, normalize_external_event
from api.app import create_app
from api.config import EnvironmentEnum, IngestionSettings
from api.dependencies import (
    get_event_repository,
    get_lifecycle_tracker,
    get_system_clock,
    get_watchdog_engine,
    reset_event_repository,
)
from engine.clock import VirtualClock
from engine.watchdog import WatchdogEngine
from synthetic.c2_scenarios import build_beacon_recovery_event


@pytest.fixture
def env():
    clock = VirtualClock(datetime(2026, 12, 18, 10, 0, 0, tzinfo=timezone.utc))
    reset_event_repository(clock=clock)
    settings = IngestionSettings(
        ENVIRONMENT=EnvironmentEnum.TESTING,
        API_KEY_REQUIRED=False,
        WATCHDOG_AUTO_EVALUATE=False,
        SYNTHETIC_MODE=True,
        TRUSTED_C2_SOURCES="trusted-p4-server",
    )
    app = create_app(app_settings=settings)
    repo = get_event_repository()
    tracker = get_lifecycle_tracker()
    engine = WatchdogEngine(repository=repo, tracker=tracker, clock=clock)
    app.dependency_overrides[get_system_clock] = lambda: clock
    app.dependency_overrides[get_watchdog_engine] = lambda: engine
    return TestClient(app), repo, tracker, engine, clock


def _ingest_c2(client: TestClient, payload: dict):
    return client.post("/api/v1/c2/ingest", json=payload)


# ------------------------------------------------------------------------------
# Realistic Agent Lifecycle & Natural Termination
# ------------------------------------------------------------------------------

def test_normal_scenario_ends_with_agent_stopped_and_never_stalls(env):
    client, repo, tracker, engine, clock = env
    res = client.post(
        "/api/v1/c2/scenarios/normal_c2_lifecycle/run",
        params={"campaign_id": "norm-stop-01", "run_id": "run-01", "seed": 42},
    )
    assert res.status_code == 200
    assert res.json()["accepted_count"] == 6

    entities = tracker.get_entities_for_run("norm-stop-01", "run-01")
    agent = next(e for e in entities if e.entity_type == "agent")
    task = next(e for e in entities if e.entity_type == "task")
    assert task.current_status == "completed"
    assert task.is_terminal is True
    assert agent.current_status == "completed"
    assert agent.is_terminal is True
    assert agent.timeout_sec is None

    # Advance clock well past timeout -> watchdog must NOT emit beacon_missed or timeout_expired
    clock.advance(500)
    emitted = engine.check_watchdogs(campaign_id="norm-stop-01", run_id="run-01")
    assert emitted == []
    assert tracker.get_alerts(campaign_id="norm-stop-01", run_id="run-01") == []


def test_task_completion_and_failure_do_not_stop_or_fail_agent(env):
    client, repo, tracker, engine, clock = env
    camp, run = "indep-task-01", "run-01"
    _ingest_c2(client, {
        "kind": "agent_registered", "campaign_id": camp, "run_id": run,
        "agent_id": "ag-1", "host_id": "h-1", "host_ip": "10.0.0.1", "timeout_sec": 30, "is_simulated": True,
    })
    _ingest_c2(client, {
        "kind": "task_started", "campaign_id": camp, "run_id": run,
        "agent_id": "ag-1", "task_id": "t-ok", "host_id": "h-1", "host_ip": "10.0.0.1", "timeout_sec": 30, "is_simulated": True,
    })
    _ingest_c2(client, {
        "kind": "task_completed", "campaign_id": camp, "run_id": run,
        "agent_id": "ag-1", "task_id": "t-ok", "host_id": "h-1", "host_ip": "10.0.0.1", "is_simulated": True,
    })
    _ingest_c2(client, {
        "kind": "task_started", "campaign_id": camp, "run_id": run,
        "agent_id": "ag-1", "task_id": "t-bad", "host_id": "h-1", "host_ip": "10.0.0.1", "timeout_sec": 30, "is_simulated": True,
    })
    _ingest_c2(client, {
        "kind": "task_failed", "campaign_id": camp, "run_id": run,
        "agent_id": "ag-1", "task_id": "t-bad", "host_id": "h-1", "host_ip": "10.0.0.1",
        "error_message": "Denied", "is_simulated": True,
    })

    ag = tracker.get_entity(camp, run, "ag-1")
    assert ag.current_status == "running"
    assert ag.is_terminal is False
    assert ag.timeout_sec == 30.0
    assert tracker.get_entity(camp, run, "t-ok").current_status == "completed"
    assert tracker.get_entity(camp, run, "t-bad").current_status == "failed"

    alerts = tracker.get_alerts(campaign_id=camp, run_id=run)
    assert len(alerts) == 1
    assert alerts[0].alert_type == "task_failed"
    assert alerts[0].severity == "critical"

    # Agent watchdog still active after task completion/failure
    clock.advance(35)
    emitted = engine.check_watchdogs(campaign_id=camp, run_id=run)
    assert len(emitted) == 1
    assert emitted[0].type == "beacon_missed"
    assert emitted[0].correlation.entity_id == "ag-1"


def test_session_and_transfer_stalls_or_closures_do_not_fail_parent_agent(env):
    client, repo, tracker, engine, clock = env
    camp, run = "indep-child-01", "run-01"
    _ingest_c2(client, {
        "kind": "agent_registered", "campaign_id": camp, "run_id": run,
        "agent_id": "ag-p", "host_id": "h-1", "host_ip": "10.0.0.1", "timeout_sec": 100, "is_simulated": True,
    })
    _ingest_c2(client, {
        "kind": "shell_established", "campaign_id": camp, "run_id": run,
        "agent_id": "ag-p", "session_id": "sh-1", "host_id": "h-1", "host_ip": "10.0.0.1", "timeout_sec": 5, "is_simulated": True,
    })
    _ingest_c2(client, {
        "kind": "exfil_started", "campaign_id": camp, "run_id": run,
        "agent_id": "ag-p", "transfer_id": "xf-1", "host_id": "h-1", "host_ip": "10.0.0.1", "timeout_sec": 5, "is_simulated": True,
    })

    clock.advance(6)
    emitted = engine.check_watchdogs(campaign_id=camp, run_id=run)
    assert {e.type for e in emitted} == {"session_stalled", "transfer_stalled"}

    ag = tracker.get_entity(camp, run, "ag-p")
    assert ag.current_status == "running"
    assert ag.is_stalled is False
    assert ag.is_terminal is False


# ------------------------------------------------------------------------------
# Strict Recovery State Machine (Path A & Path B) + Stale/Duplicate/Timeout Guards
# ------------------------------------------------------------------------------

def test_beacon_lost_path_a_temporary_disconnection_and_recovery(env):
    client, repo, tracker, engine, clock = env
    camp, run = "stall-path-a", "run-01"
    res = client.post(
        "/api/v1/c2/scenarios/beacon_lost_agent_stall/run",
        params={"campaign_id": camp, "run_id": run, "seed": 11},
    )
    assert res.status_code == 200
    agent = next(e for e in tracker.get_entities_for_run(camp, run) if e.entity_type == "agent")

    # 1. ACTIVE -> STALLED
    clock.advance(2)
    emitted = engine.check_watchdogs(campaign_id=camp, run_id=run)
    assert len(emitted) == 1
    assert emitted[0].type == "beacon_missed"
    assert tracker.get_entity(camp, run, agent.entity_id).current_status == "stalled"
    alerts = tracker.get_alerts(campaign_id=camp, run_id=run)
    assert len(alerts) == 1
    assert alerts[0].current_status == "active"

    # 2. Fresh valid beacon before grace expiry -> STALLED -> ACTIVE, alert RESOLVED
    clock.advance(0.5)
    rec_payload = build_beacon_recovery_event(
        campaign_id=camp,
        run_id=run,
        agent_id=agent.entity_id,
        ts=clock.now(),
        seed=11,
    )
    rec_res = _ingest_c2(client, rec_payload)
    assert rec_res.status_code == 200
    assert rec_res.json()["accepted_count"] == 1

    ag_after = tracker.get_entity(camp, run, agent.entity_id)
    assert ag_after.current_status == "running"
    assert ag_after.is_stalled is False

    alerts_after = tracker.get_alerts(campaign_id=camp, run_id=run)
    assert len(alerts_after) == 1
    assert alerts_after[0].current_status == "resolved"
    assert alerts_after[0].is_recovered is True
    assert alerts_after[0].recovered_at is not None

    # 3. Duplicate beacon does not create duplicate recovery or alerts
    dup_res = _ingest_c2(client, rec_payload)
    assert dup_res.json()["deduplicated_count"] == 1
    assert len(tracker.get_alerts(campaign_id=camp, run_id=run)) == 1


def test_beacon_lost_path_b_permanent_disconnection_and_terminal_immutability(env):
    client, repo, tracker, engine, clock = env
    camp, run = "stall-path-b", "run-01"
    client.post(
        "/api/v1/c2/scenarios/beacon_lost_agent_stall/run",
        params={"campaign_id": camp, "run_id": run, "seed": 22},
    )
    agent = next(e for e in tracker.get_entities_for_run(camp, run) if e.entity_type == "agent")

    # Stall
    clock.advance(2)
    engine.check_watchdogs(campaign_id=camp, run_id=run)
    # Grace period expires -> TIMED_OUT
    clock.advance(2)
    emitted = engine.check_watchdogs(campaign_id=camp, run_id=run)
    assert len(emitted) == 1
    assert emitted[0].type == "timeout_expired"

    ag = tracker.get_entity(camp, run, agent.entity_id)
    assert ag.current_status == "timeout"
    assert ag.is_terminal is True

    # Late beacon after timeout must NOT revive old terminal lifecycle
    clock.advance(1)
    late_beacon = build_beacon_recovery_event(
        campaign_id=camp, run_id=run, agent_id=agent.entity_id, ts=clock.now(), seed=22
    )
    _ingest_c2(client, late_beacon)
    ag_after = tracker.get_entity(camp, run, agent.entity_id)
    assert ag_after.current_status == "timeout"
    assert ag_after.is_terminal is True

    alerts = tracker.get_alerts(campaign_id=camp, run_id=run)
    assert len(alerts) == 1
    assert alerts[0].current_status == "timed_out"


def test_stale_beacon_and_cross_run_beacon_do_not_recover_stalled_agent(env):
    client, repo, tracker, engine, clock = env
    camp = "stale-guard"
    _ingest_c2(client, {
        "kind": "agent_registered", "campaign_id": camp, "run_id": "run-01",
        "ts": "2026-12-18T10:00:00Z", "sequence_number": 10,
        "agent_id": "ag-s", "host_id": "h-1", "host_ip": "10.0.0.1", "timeout_sec": 5, "is_simulated": True,
    })
    clock.advance(6)
    engine.check_watchdogs(campaign_id=camp, run_id="run-01")
    assert tracker.get_entity(camp, "run-01", "ag-s").is_stalled is True

    # Stale beacon (older ts & lower sequence_number) must NOT recover
    _ingest_c2(client, {
        "kind": "beacon_checkin", "campaign_id": camp, "run_id": "run-01",
        "ts": "2026-12-18T09:59:00Z", "sequence_number": 5,
        "agent_id": "ag-s", "host_id": "h-1", "host_ip": "10.0.0.1", "is_simulated": True,
    })
    assert tracker.get_entity(camp, "run-01", "ag-s").is_stalled is True

    # Beacon from another run must NOT recover run-01
    _ingest_c2(client, {
        "kind": "beacon_checkin", "campaign_id": camp, "run_id": "run-02",
        "ts": clock.now().isoformat(), "sequence_number": 20,
        "agent_id": "ag-s", "host_id": "h-1", "host_ip": "10.0.0.1", "is_simulated": True,
    })
    assert tracker.get_entity(camp, "run-01", "ag-s").is_stalled is True


def test_reregistration_incarnation_policy(env):
    client, repo, tracker, engine, clock = env
    camp, run = "incarnation-test", "run-01"
    _ingest_c2(client, {
        "kind": "agent_registered", "campaign_id": camp, "run_id": run,
        "agent_id": "ag-inc", "incarnation_id": "inc-1",
        "host_id": "h-1", "host_ip": "10.0.0.1", "timeout_sec": 30, "is_simulated": True,
    })
    _ingest_c2(client, {
        "kind": "agent_stopped", "campaign_id": camp, "run_id": run,
        "agent_id": "ag-inc", "host_id": "h-1", "host_ip": "10.0.0.1", "is_simulated": True,
    })
    assert tracker.get_entity(camp, run, "ag-inc").is_terminal is True

    # Re-registration WITHOUT new incarnation_id does not revive terminal instance
    _ingest_c2(client, {
        "kind": "agent_registered", "campaign_id": camp, "run_id": run,
        "agent_id": "ag-inc", "host_id": "h-1", "host_ip": "10.0.0.1", "timeout_sec": 30, "is_simulated": True,
    })
    assert tracker.get_entity(camp, run, "ag-inc").current_status == "completed"

    # Re-registration WITH distinct incarnation_id creates new lifecycle instance
    _ingest_c2(client, {
        "kind": "agent_registered", "campaign_id": camp, "run_id": run,
        "agent_id": "ag-inc", "incarnation_id": "inc-2",
        "host_id": "h-1", "host_ip": "10.0.0.1", "timeout_sec": 30, "is_simulated": True,
    })
    inc2 = tracker.get_entity(camp, run, "ag-inc@inc-2")
    assert inc2 is not None
    assert inc2.current_status == "running"
    assert inc2.is_terminal is False


# ------------------------------------------------------------------------------
# Phase B: Normalizer Does Not Fabricate External Measurements & Provenance
# ------------------------------------------------------------------------------

def test_external_normalizer_does_not_fabricate_measurements_and_marks_policy_timeout():
    ev = normalize_external_event({
        "source": "p6_exfil",
        "type": "transfer_completed",
        "entity_id": "xfer-ext-minimal",
        "host_ip": "10.50.0.5",
        "is_simulated": False,
    })
    assert ev.metadata.is_simulated is False
    assert ev.metadata.provenance.value == "unverified_external"
    # Optional measurements must remain None rather than invented defaults
    assert ev.details.total_bytes_transferred is None
    assert ev.details.effective_throughput_bps is None
    assert ev.details.verification_hash is None

    # Policy-derived timeout vs source-provided timeout
    reg_policy = normalize_external_event({
        "source": "p4_c2",
        "type": "agent_registered",
        "entity_id": "ag-policy",
        "host_ip": "10.50.0.6",
    })
    assert reg_policy.timeout_sec == 30
    assert reg_policy.timeout_origin == "internal_policy"

    reg_source = normalize_external_event({
        "source": "p4_c2",
        "type": "agent_registered",
        "entity_id": "ag-src",
        "host_ip": "10.50.0.7",
        "timeout_sec": 90,
    })
    assert reg_source.timeout_sec == 90
    assert reg_source.timeout_origin == "source"

    # Missing required error_message on external task_failed must be rejected
    with pytest.raises(NormalizationError):
        normalize_external_event({
            "source": "p4_c2",
            "type": "task_failed",
            "entity_id": "task-ext-bad",
            "parent_id": "ag-src",
            "host_ip": "10.50.0.7",
            "is_simulated": False,
        })


# ------------------------------------------------------------------------------
# SQLite Restart Reconstruction
# ------------------------------------------------------------------------------

def test_sqlite_restart_reconstruction_preserves_lifecycle_and_alerts(tmp_path):
    from api.storage.sqlite import SQLiteEventRepository

    db_file = str(tmp_path / "restart_test.db")
    reset_event_repository()
    repo1 = SQLiteEventRepository(db_path=db_file)
    settings1 = IngestionSettings(
        ENVIRONMENT=EnvironmentEnum.TESTING,
        STORAGE_TYPE="sqlite",
        SQLITE_DB_PATH=db_file,
        WATCHDOG_AUTO_EVALUATE=False,
    )
    app1 = create_app(app_settings=settings1)
    app1.dependency_overrides[get_event_repository] = lambda: repo1
    with TestClient(app1) as c1:
        r = c1.post("/api/v1/c2/scenarios/normal_c2_lifecycle/run", params={"campaign_id": "persist-c", "run_id": "run-01", "seed": 5})
        assert r.status_code == 200
    repo1.close()

    # Simulate process restart: reset tracker/watchdog singletons and open new SQLite repo + app
    reset_event_repository()
    repo2 = SQLiteEventRepository(db_path=db_file)
    settings2 = IngestionSettings(
        ENVIRONMENT=EnvironmentEnum.TESTING,
        STORAGE_TYPE="sqlite",
        SQLITE_DB_PATH=db_file,
        WATCHDOG_AUTO_EVALUATE=False,
    )
    app2 = create_app(app_settings=settings2)
    app2.dependency_overrides[get_event_repository] = lambda: repo2
    with TestClient(app2) as c2:
        ents = c2.get("/api/v1/analytics/entities?campaign_id=persist-c&run_id=run-01").json()
        assert len(ents) == 2
        assert all(e["current_status"] == "completed" and e["is_terminal"] is True for e in ents)
        assert all(e["provenance"] == "simulated" for e in ents)
    repo2.close()


# ------------------------------------------------------------------------------
# Scenarios 2, 3, 4 & Scenario 5 API Paths A & B
# ------------------------------------------------------------------------------

def test_scenario_2_multi_agent_independent_stops_and_no_timeout(env):
    client, repo, tracker, engine, clock = env
    camp, run = "sc2-multi-stop", "run-01"
    res = client.post(
        "/api/v1/c2/scenarios/multi_agent_host_correlation/run",
        params={"campaign_id": camp, "run_id": run, "seed": 77},
    )
    assert res.status_code == 200
    assert res.json()["accepted_count"] == 10

    entities = tracker.get_entities_for_run(camp, run)
    agents = [e for e in entities if e.entity_type == "agent"]
    tasks = [e for e in entities if e.entity_type == "task"]
    transfers = [e for e in entities if e.entity_type == "transfer"]
    assert len(agents) == 2
    assert len(tasks) == 2
    assert len(transfers) == 1
    assert all(e.current_status == "completed" and e.is_terminal is True for e in entities)

    # Watchdog must emit 0 alerts after both agents explicitly stopped
    clock.advance(500)
    assert engine.check_watchdogs(campaign_id=camp, run_id=run) == []
    assert tracker.get_alerts(campaign_id=camp, run_id=run) == []


def test_stopping_one_agent_does_not_affect_second_agent(env):
    client, repo, tracker, engine, clock = env
    camp, run = "two-agents-indep", "run-01"
    _ingest_c2(client, {
        "kind": "agent_registered", "campaign_id": camp, "run_id": run,
        "agent_id": "ag-A", "host_id": "h-A", "host_ip": "10.0.0.1", "timeout_sec": 20, "is_simulated": True,
    })
    _ingest_c2(client, {
        "kind": "agent_registered", "campaign_id": camp, "run_id": run,
        "agent_id": "ag-B", "host_id": "h-B", "host_ip": "10.0.0.2", "timeout_sec": 20, "is_simulated": True,
    })
    _ingest_c2(client, {
        "kind": "agent_stopped", "campaign_id": camp, "run_id": run,
        "agent_id": "ag-A", "host_id": "h-A", "host_ip": "10.0.0.1", "is_simulated": True,
    })

    ag_a = tracker.get_entity(camp, run, "ag-A")
    ag_b = tracker.get_entity(camp, run, "ag-B")
    assert ag_a.current_status == "completed" and ag_a.is_terminal is True
    assert ag_b.current_status == "running" and ag_b.is_terminal is False

    # Only ag-B should stall when clock advances
    clock.advance(25)
    emitted = engine.check_watchdogs(campaign_id=camp, run_id=run)
    assert len(emitted) == 1
    assert emitted[0].correlation.entity_id == "ag-B"


def test_scenarios_3_and_4_complete_child_then_explicitly_stop_agent(env):
    client, repo, tracker, engine, clock = env

    # Scenario 3: Shell Lifecycle
    res3 = client.post(
        "/api/v1/c2/scenarios/shell_lifecycle/run",
        params={"campaign_id": "sc3-shell", "run_id": "run-01", "seed": 88},
    )
    assert res3.status_code == 200
    assert res3.json()["accepted_count"] == 6
    ents3 = tracker.get_entities_for_run("sc3-shell", "run-01")
    assert len(ents3) == 2
    assert all(e.current_status == "completed" and e.is_terminal is True for e in ents3)

    # Scenario 4: Exfiltration Lifecycle
    res4 = client.post(
        "/api/v1/c2/scenarios/exfiltration_lifecycle/run",
        params={"campaign_id": "sc4-exfil", "run_id": "run-01", "seed": 99},
    )
    assert res4.status_code == 200
    assert res4.json()["accepted_count"] == 5
    ents4 = tracker.get_entities_for_run("sc4-exfil", "run-01")
    assert len(ents4) == 2
    assert all(e.current_status == "completed" and e.is_terminal is True for e in ents4)

    clock.advance(500)
    assert engine.check_watchdogs(campaign_id="sc3-shell", run_id="run-01") == []
    assert engine.check_watchdogs(campaign_id="sc4-exfil", run_id="run-01") == []


def test_scenario_5_api_paths_a_recovery_and_b_timeout(env):
    client, repo, tracker, engine, clock = env

    # Path A: Temporary disconnection + recovery
    res_a = client.post(
        "/api/v1/c2/scenarios/beacon_lost_agent_stall/run",
        params={"campaign_id": "sc5-api", "run_id": "run-a", "seed": 10, "path": "recovery"},
    )
    assert res_a.status_code == 200
    data_a = res_a.json()
    assert data_a["path"] == "recovery"
    assert data_a["watchdog_events_emitted"] == 1
    assert data_a["accepted_count"] == 3

    ag_a = tracker.get_entities_for_run("sc5-api", "run-a")[0]
    assert ag_a.current_status == "running"
    assert ag_a.is_stalled is False
    alerts_a = tracker.get_alerts(campaign_id="sc5-api", run_id="run-a")
    assert len(alerts_a) == 1
    assert alerts_a[0].current_status == "resolved"
    assert alerts_a[0].is_recovered is True

    # Path B: Permanent disconnection -> TIMED_OUT
    res_b = client.post(
        "/api/v1/c2/scenarios/beacon_lost_agent_stall/run",
        params={"campaign_id": "sc5-api", "run_id": "run-b", "seed": 20, "path": "timeout"},
    )
    assert res_b.status_code == 200
    data_b = res_b.json()
    assert data_b["path"] == "timeout"
    assert data_b["watchdog_events_emitted"] == 2

    ag_b = tracker.get_entities_for_run("sc5-api", "run-b")[0]
    assert ag_b.current_status == "timeout"
    assert ag_b.is_terminal is True
    alerts_b = tracker.get_alerts(campaign_id="sc5-api", run_id="run-b")
    assert len(alerts_b) == 1
    assert alerts_b[0].current_status == "timed_out"
