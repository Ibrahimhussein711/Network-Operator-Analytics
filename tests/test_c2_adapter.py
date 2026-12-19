"""
Tests for the Single P4 C2 Interface (adapters/c2_adapter.py & POST /api/v1/c2/ingest).
Verifies C2-relayed agent, task, shell (P5), and exfil (P6) ingestion and lineage.
"""

from datetime import datetime, timezone
import pytest
from fastapi.testclient import TestClient

from adapters.c2_adapter import c2_file_to_events, c2_payload_to_events
from adapters.normalizer import NormalizationError
from api.app import create_app
from api.config import EnvironmentEnum, IngestionSettings
from api.dependencies import get_system_clock, reset_event_repository
from engine.clock import VirtualClock


@pytest.fixture
def c2_client():
    clock = VirtualClock(datetime(2026, 12, 10, 12, 0, 0, tzinfo=timezone.utc))
    reset_event_repository(clock=clock)
    settings = IngestionSettings(
        ENVIRONMENT=EnvironmentEnum.TESTING,
        API_KEY_REQUIRED=False,
        WATCHDOG_AUTO_EVALUATE=False,
    )
    app = create_app(app_settings=settings)
    app.dependency_overrides[get_system_clock] = lambda: clock
    return TestClient(app)


def test_c2_adapter_maps_all_red_capabilities_with_agent_lineage():
    events = c2_file_to_events(
        "samples/c2_relay_sample.json",
        default_campaign_id="camp-c2-test",
        default_run_id="run-01",
    )
    assert len(events) == 9
    sources = {ev.source.value for ev in events}
    assert sources == {"p4_c2", "p5_shell", "p6_exfil"}

    # Verify C2-relayed shell and exfil inherit parent_id from C2 agent
    shell_ev = next(ev for ev in events if ev.source.value == "p5_shell")
    assert shell_ev.correlation.parent_id == "c2-agent-01"

    exfil_ev = next(ev for ev in events if ev.source.value == "p6_exfil")
    assert exfil_ev.correlation.parent_id == "c2-agent-pivot-02"
    assert exfil_ev.host.role.value == "pivot"


def test_c2_adapter_rejects_unknown_kind():
    with pytest.raises(NormalizationError):
        c2_payload_to_events({"kind": "unknown_c2_op", "agent_id": "a1"})


def test_c2_ingest_endpoint_single_and_batch(c2_client):
    # 1. Single C2 payload
    res_single = c2_client.post(
        "/api/v1/c2/ingest",
        json={
            "campaign_id": "camp-c2-api",
            "run_id": "run-01",
            "kind": "agent_registered",
            "agent_id": "c2-agent-single",
            "host_id": "target-01",
            "host_ip": "10.0.0.5",
            "c2_ip": "198.51.100.10",
            "timeout_sec": 30,
        },
    )
    assert res_single.status_code == 200
    assert res_single.json()["accepted_count"] == 1

    # 2. C2-relayed shell + exfil batch
    res_batch = c2_client.post(
        "/api/v1/c2/ingest",
        json={
            "events": [
                {
                    "campaign_id": "camp-c2-api",
                    "run_id": "run-01",
                    "kind": "shell_requested",
                    "agent_id": "c2-agent-single",
                    "session_id": "sess-via-c2",
                    "host_id": "target-01",
                    "host_ip": "10.0.0.5",
                    "timeout_sec": 20,
                },
                {
                    "campaign_id": "camp-c2-api",
                    "run_id": "run-01",
                    "kind": "exfil_started",
                    "agent_id": "c2-agent-single",
                    "transfer_id": "xfer-via-c2",
                    "host_id": "target-01",
                    "host_ip": "10.0.0.5",
                    "total_size_bytes": 2048,
                    "timeout_sec": 30,
                },
            ]
        },
    )
    assert res_batch.status_code == 200
    assert res_batch.json()["accepted_count"] == 2

    # 3. Verify topology shows parent -> spawned edges from C2 agent to shell/exfil
    topo = c2_client.get("/api/v1/analytics/topology?campaign_id=camp-c2-api&run_id=run-01")
    assert topo.status_code == 200
    edges = topo.json()["edges"]
    spawned_edges = {(e["source"], e["target"]) for e in edges if e["edge_type"] == "spawned"}
    assert ("entity:c2-agent-single", "entity:sess-via-c2") in spawned_edges
    assert ("entity:c2-agent-single", "entity:xfer-via-c2") in spawned_edges


def test_c2_ingest_endpoint_returns_422_on_invalid_payload(c2_client):
    res = c2_client.post("/api/v1/c2/ingest", json={"kind": "bad_kind"})
    assert res.status_code == 422


def test_c2_field_mapping_loaded_from_json_config(tmp_path):
    import json
    from adapters.c2_adapter import load_c2_field_mapping

    kind_map, source_map = load_c2_field_mapping()
    assert kind_map["agent_registered"] == "agent_registered"
    assert source_map["connection_failed"] == "p5_shell"

    custom_cfg = tmp_path / "custom_mapping.json"
    custom_cfg.write_text(
        json.dumps({
            "kind_to_canonical_type": {"p4_custom_beacon": "beacon_checkin"},
            "source_by_canonical_type": {"beacon_checkin": "p4_c2"},
        }),
        encoding="utf-8",
    )
    ck, cs = load_c2_field_mapping(custom_cfg)
    assert ck == {"p4_custom_beacon": "beacon_checkin"}
    assert cs == {"beacon_checkin": "p4_c2"}


def test_request_size_limit_returns_413(c2_client):
    res = c2_client.post(
        "/api/v1/c2/ingest",
        content=b"{}",
        headers={"Content-Type": "application/json", "Content-Length": str(6 * 1024 * 1024)},
    )
    assert res.status_code == 413
    assert res.json()["error"] == "PAYLOAD_TOO_LARGE"


def test_replay_c2_log_parses_json_and_ndjson(tmp_path):
    import json
    from scripts.replay_c2_log import load_c2_records

    ndjson_file = tmp_path / "sample.ndjson"
    ndjson_file.write_text(
        json.dumps({"kind": "agent_registered", "agent_id": "a1"}) + "\n"
        + json.dumps({"kind": "beacon_checkin", "agent_id": "a1"}) + "\n",
        encoding="utf-8",
    )
    recs = load_c2_records(ndjson_file)
    assert len(recs) == 2
    assert recs[0]["kind"] == "agent_registered"
    assert recs[1]["kind"] == "beacon_checkin"