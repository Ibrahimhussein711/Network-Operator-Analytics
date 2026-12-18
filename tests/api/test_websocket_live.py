from uuid import uuid4
from fastapi.testclient import TestClient

from api.app import create_app
from api.config import IngestionSettings
from api.dependencies import get_event_repository, get_lifecycle_tracker
from api.storage.memory import ThreadSafeInMemoryEventRepository
from engine.tracker import LifecycleTracker


def _make_test_client() -> TestClient:
    settings = IngestionSettings(
        STORAGE_TYPE="memory",
        API_KEY_REQUIRED=False,
        WATCHDOG_AUTO_EVALUATE=False,
    )
    app = create_app(settings)
    repo = ThreadSafeInMemoryEventRepository()
    tracker = LifecycleTracker()
    app.dependency_overrides[get_event_repository] = lambda: repo
    app.dependency_overrides[get_lifecycle_tracker] = lambda: tracker
    return TestClient(app)


def test_websocket_receives_live_demo_and_filtered_events():
    client = _make_test_client()

    with client:
        with client.websocket_connect("/api/v1/ws/live?campaign_id=ws-camp-1") as ws:
            hello = ws.receive_json()
            assert hello["kind"] == "connected"
            assert hello["campaign_id"] == "ws-camp-1"

            # Unmatched campaign should not arrive on filtered socket
            other_res = client.post("/api/v1/c2/scenarios/normal_c2_lifecycle/run?campaign_id=other-camp")
            assert other_res.status_code == 200

            # Matched campaign must stream over WebSocket immediately
            match_res = client.post("/api/v1/c2/scenarios/normal_c2_lifecycle/run?campaign_id=ws-camp-1&run_id=run-live")
            assert match_res.status_code == 200
            accepted = match_res.json()["accepted_count"]
            assert accepted >= 1

            msg = ws.receive_json()
            assert msg["kind"] == "telemetry_event"
            assert msg["campaign_id"] == "ws-camp-1"
            assert msg["run_id"] == "run-live"
            assert msg["event"]["campaign_id"] == "ws-camp-1"


def test_websocket_receives_single_ingested_event():
    client = _make_test_client()

    with client:
        with client.websocket_connect("/api/v1/ws/live") as ws:
            hello = ws.receive_json()
            assert hello["kind"] == "connected"

            event_id = str(uuid4())
            payload = {
                "event_id": event_id,
                "schema_version": "1.0.0",
                "campaign_id": "ws-single",
                "run_id": "run-01",
                "ts": "2026-12-17T10:00:00Z",
                "source": "p4_c2",
                "type": "agent_registered",
                "status": "running",
                "host": {"host_id": "ws-host-1", "ip": "10.10.20.99", "role": "target"},
                "technique": {
                    "id": "p4-http-beacon",
                    "internal_name": "HTTP C2",
                    "attack_id": "T1071.001",
                    "attack_name": "Application Layer Protocol: Web Protocols",
                    "tactic": "Command and Control",
                },
                "correlation": {"entity_id": "agent-ws-1", "entity_type": "agent", "parent_id": None},
                "timeout_sec": 30,
                "details": {
                    "channel": "https",
                    "agent_version": "1.2.0",
                    "beacon_interval_sec": 10,
                    "jitter_percent": 10,
                    "encryption_scheme": "aes-256-gcm",
                    "supported_executors": ["simulated_posix"],
                },
                "metadata": {"is_simulated": False, "generator": "ws-test", "inferred": False},
            }

            post_res = client.post("/api/v1/events", json=payload)
            assert post_res.status_code == 201

            msg = ws.receive_json()
            assert msg["kind"] == "telemetry_event"
            assert msg["event"]["event_id"] == event_id
            assert msg["event"]["metadata"]["is_simulated"] is False