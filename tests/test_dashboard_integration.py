"""
Integration tests for Frontend Dashboard serving, Watchdog trigger endpoint, and C2 pipeline.
"""

from fastapi.testclient import TestClient
import pytest

from api.app import create_app
from api.dependencies import reset_event_repository


@pytest.fixture(autouse=True)
def clean_state():
    reset_event_repository()
    yield
    reset_event_repository()


@pytest.fixture
def client():
    app = create_app()
    return TestClient(app)


def test_dashboard_routes_serve_html(client):
    """Verify GET / and GET /dashboard return HTML dashboard."""
    resp_root = client.get("/")
    assert resp_root.status_code == 200
    assert "text/html" in resp_root.headers.get("content-type", "")
    assert "Project 07 // Red Team Network Operator Analytics" in resp_root.text

    resp_dash = client.get("/dashboard")
    assert resp_dash.status_code == 200
    assert "text/html" in resp_dash.headers.get("content-type", "")


def test_watchdog_trigger_endpoint_execution(client):
    """Verify POST /api/v1/watchdogs/trigger executes watchdog cycle."""
    resp = client.post("/api/v1/watchdogs/trigger")
    assert resp.status_code == 200
    assert isinstance(resp.json(), list)


def test_end_to_end_analytics_pipeline(client):
    """Verify full C2-first pipeline: C2 scenario -> entity tracking -> report generation."""
    resp_run = client.post(
        "/api/v1/c2/scenarios/normal_c2_lifecycle/run",
        params={"campaign_id": "e2e-camp", "run_id": "run-01", "seed": 42},
    )
    assert resp_run.status_code == 200
    data = resp_run.json()
    assert data["accepted_count"] == 6

    # Overview analytics
    resp_ov = client.get("/api/v1/analytics/overview?campaign_id=e2e-camp")
    assert resp_ov.status_code == 200
    ov = resp_ov.json()
    assert ov["total_events"] == 6
    assert ov["entities"]["active_agents"] == 0  # agent_stopped completed the agent cleanly
    assert ov["provenance_summary"]["simulated"] == 6

    # Entity states
    resp_ent = client.get("/api/v1/analytics/entities?campaign_id=e2e-camp")
    assert resp_ent.status_code == 200
    entities = resp_ent.json()
    assert len(entities) == 2
    task_entity = next(e for e in entities if e["entity_type"] == "task")
    assert task_entity["is_terminal"] is True
    assert task_entity["current_status"] == "completed"

    # Campaign report
    resp_rep = client.get("/api/v1/analytics/campaigns/e2e-camp/report")
    assert resp_rep.status_code == 200
    rep = resp_rep.json()
    assert rep["campaign_id"] == "e2e-camp"
    assert rep["total_events"] == 6
    assert rep["total_agents"] == 1
    assert rep["total_tasks"] == 1
