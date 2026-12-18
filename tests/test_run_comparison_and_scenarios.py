"""
Tests for multi-run comparison and the 5 C2-first synthetic scenarios.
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


def test_all_c2_scenarios_execution_and_watchdog_triggers(app_client):
    """Verifies that all 5 C2 scenarios execute through C2 ingestion and trigger expected watchdogs."""
    client, engine, clock = app_client

    scenarios = [
        ("normal_c2_lifecycle", 0),
        ("multi_agent_host_correlation", 0),
        ("shell_lifecycle", 0),
        ("exfiltration_lifecycle", 0),
        ("beacon_lost_agent_stall", 1),
    ]

    for sc, expected_watchdog_count in scenarios:
        camp = f"camp-test-{sc}"
        res = client.post(
            f"/api/v1/c2/scenarios/{sc}/run",
            params={"campaign_id": camp, "run_id": "run-01", "seed": 100},
        )
        assert res.status_code == 200, f"Scenario {sc} failed: {res.text}"
        data = res.json()
        assert data["status"] == "success"
        assert data["is_simulated"] is True
        assert data["provenance"] == "simulated"
        assert data["accepted_count"] > 0

        clock.advance(2)
        emitted = engine.check_watchdogs(campaign_id=camp, run_id="run-01")
        assert len(emitted) == expected_watchdog_count, (
            f"Scenario {sc}: expected {expected_watchdog_count} watchdog events, got {len(emitted)}"
        )


def test_multi_run_comparison_endpoint(app_client):
    """Verifies that GET /analytics/campaigns/{campaign_id}/compare compares two C2 runs."""
    client, engine, clock = app_client
    campaign_id = "camp-comparison-01"

    res_a = client.post(
        "/api/v1/c2/scenarios/normal_c2_lifecycle/run",
        params={"campaign_id": campaign_id, "run_id": "run-01", "seed": 1},
    )
    assert res_a.status_code == 200

    res_b = client.post(
        "/api/v1/c2/scenarios/beacon_lost_agent_stall/run",
        params={"campaign_id": campaign_id, "run_id": "run-02", "seed": 2},
    )
    assert res_b.status_code == 200

    clock.advance(3)
    engine.check_watchdogs(campaign_id=campaign_id, run_id="run-02")

    comp_res = client.get(f"/api/v1/analytics/campaigns/{campaign_id}/compare?run_a=run-01&run_b=run-02")
    assert comp_res.status_code == 200
    comp_data = comp_res.json()

    assert comp_data["campaign_id"] == campaign_id
    assert comp_data["run_a"]["run_id"] == "run-01"
    assert comp_data["run_b"]["run_id"] == "run-02"
    assert comp_data["provenance_compatible"] is True
    assert comp_data["differences"]["stalled_entities_delta"] == 1
