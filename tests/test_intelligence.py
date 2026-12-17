from pathlib import Path
from fastapi.testclient import TestClient

from adapters import normalize_external_event, zeek_file_to_events
from api.app import create_app
from api.config import EnvironmentEnum, IngestionSettings
from api.dependencies import reset_event_repository


def _create_test_client():
    reset_event_repository()
    test_settings = IngestionSettings(
        ENVIRONMENT=EnvironmentEnum.TESTING,
        WATCHDOG_AUTO_EVALUATE=False,
    )
    return TestClient(create_app(test_settings))


def test_mitre_matrix_endpoint_with_zeek_and_synthetic_data():
    """Verifies GET /api/v1/analytics/mitre aggregates tactics, techniques, and entity outcomes."""
    sample_path = Path(__file__).resolve().parent.parent / "samples" / "zeek_conn_sample.log"
    events = zeek_file_to_events(sample_path, campaign_id="intel-camp-01", run_id="run-01")

    with _create_test_client() as client:
        ingest_resp = client.post(
            "/api/v1/events/batch",
            json={"events": [ev.model_dump(mode="json") for ev in events]},
        )
        assert ingest_resp.status_code == 200

        res = client.get("/api/v1/analytics/mitre?campaign_id=intel-camp-01&run_id=run-01")
        assert res.status_code == 200
        data = res.json()

        assert data["unique_tactics_count"] == 3
        attack_ids = {t["attack_id"] for t in data["techniques"]}
        assert {"T1071.001", "T1059", "T1048.003", "T1048"}.issubset(attack_ids)
        assert all(t["real_events"] > 0 for t in data["techniques"])


def test_topology_endpoint_tracks_pivots_hosts_and_parent_child_links():
    """Verifies GET /api/v1/analytics/topology reconstructs hosts, pivots, entities, and edges."""
    pivot_agent = normalize_external_event(
        {
            "campaign_id": "topo-camp-01",
            "run_id": "run-01",
            "source": "p4_c2",
            "type": "agent_registered",
            "entity_id": "agent-pivot-01",
            "host_id": "dmz-pivot-host",
            "host_ip": "10.10.1.5",
            "host_role": "pivot",
            "dst_ip": "192.168.50.10",
        }
    )
    child_session = normalize_external_event(
        {
            "campaign_id": "topo-camp-01",
            "run_id": "run-01",
            "source": "p5_shell",
            "type": "connection_established",
            "entity_id": "sess-child-01",
            "parent_id": "agent-pivot-01",
            "host_id": "dmz-pivot-host",
            "host_ip": "10.10.1.5",
            "host_role": "pivot",
            "dst_ip": "10.10.99.20",
            "dst_port": 4444,
        }
    )

    with _create_test_client() as client:
        resp = client.post(
            "/api/v1/events/batch",
            json={"events": [pivot_agent.model_dump(mode="json"), child_session.model_dump(mode="json")]},
        )
        assert resp.status_code == 200

        res = client.get("/api/v1/analytics/topology?campaign_id=topo-camp-01&run_id=run-01")
        assert res.status_code == 200
        topo = res.json()

        assert topo["summary"]["total_hosts"] == 1
        assert topo["summary"]["pivot_hosts"] == ["dmz-pivot-host"]
        assert topo["summary"]["total_entities"] == 2

        edge_types = {e["edge_type"] for e in topo["edges"]}
        assert {"runs_on", "spawned", "network_flow"}.issubset(edge_types)
        assert any(
            e["edge_type"] == "spawned"
            and e["source"] == "entity:agent-pivot-01"
            and e["target"] == "entity:sess-child-01"
            for e in topo["edges"]
        )