"""
Tests for Two-Run Execution (Clean run-01 vs Hostile run-02) and Multi-Run Comparison.
"""

from datetime import datetime, timezone
import pytest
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
from engine.clock import VirtualClock
from engine.watchdog import WatchdogEngine


@pytest.fixture
def mock_clock():
    return VirtualClock(datetime(2026, 11, 25, 12, 0, 0, tzinfo=timezone.utc))


@pytest.fixture
def app_client(mock_clock):
    reset_event_repository(clock=mock_clock)
    settings = IngestionSettings(
        ENVIRONMENT=EnvironmentEnum.TESTING,
        API_KEY_REQUIRED=False,
        WATCHDOG_AUTO_EVALUATE=False,
        SYNTHETIC_MODE=True,
    )
    app = create_app(app_settings=settings)
    repo = get_event_repository()
    tracker = get_lifecycle_tracker()
    engine = WatchdogEngine(repository=repo, tracker=tracker, clock=mock_clock)
    app.dependency_overrides[get_system_clock] = lambda: mock_clock
    app.dependency_overrides[get_watchdog_engine] = lambda: engine
    return TestClient(app), engine, mock_clock


def test_clean_run01_and_hostile_run02_execution_and_watchdog_detections(app_client):
    client, engine, clock = app_client
    camp = "demo-two-runs"

    # 1. Clean Operations -> run-01
    res1 = client.post(
        "/api/v1/c2/runs/clean/execute",
        params={"campaign_id": camp, "seed": 42},
    )
    assert res1.status_code == 200, res1.text
    d1 = res1.json()
    assert d1["run_id"] == "run-01"
    assert d1["final_outcome"] == "SUCCESS"
    assert d1["watchdog_events_emitted"] == 0

    alerts1 = client.get(f"/api/v1/analytics/alerts?campaign_id={camp}&run_id=run-01").json()
    assert alerts1["total_active"] == 0
    assert alerts1["total_historical"] == 0

    # 2. Hostile Operations -> run-02
    res2 = client.post(
        "/api/v1/c2/runs/hostile/execute",
        params={"campaign_id": camp, "seed": 42},
    )
    assert res2.status_code == 200, res2.text
    d2 = res2.json()
    assert d2["run_id"] == "run-02"
    assert d2["watchdog_events_emitted"] >= 3  # silent-drop agent + stalled task/shell/exfil

    alerts2 = client.get(f"/api/v1/analytics/alerts?campaign_id={camp}&run_id=run-02").json()
    assert alerts2["total_active"] + alerts2["total_historical"] >= 5


def test_multi_run_comparison_endpoint(app_client):
    """Verifies Run 01 (clean) vs Run 02 (hostile) comparison within the same Campaign."""
    client, engine, clock = app_client
    campaign_id = "camp-comparison-01"

    res_a = client.post("/api/v1/c2/runs/clean/execute", params={"campaign_id": campaign_id, "seed": 42})
    assert res_a.status_code == 200

    res_b = client.post("/api/v1/c2/runs/hostile/execute", params={"campaign_id": campaign_id, "seed": 42})
    assert res_b.status_code == 200

    comp_res = client.get(f"/api/v1/analytics/campaigns/{campaign_id}/compare?run_a=run-01&run_b=run-02")
    assert comp_res.status_code == 200
    comp_data = comp_res.json()

    assert comp_data["campaign_id"] == campaign_id
    assert comp_data["run_a"]["run_id"] == "run-01"
    assert comp_data["run_b"]["run_id"] == "run-02"
    assert comp_data["run_a"]["tasks_completed"] == 9
    assert comp_data["run_a"]["tasks_failed"] == 0
    assert comp_data["run_b"]["tasks_failed"] == 4
    assert comp_data["run_b"]["stalled_entities"] >= 1
    assert comp_data["provenance_compatible"] is True
