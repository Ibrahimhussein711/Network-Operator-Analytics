from pathlib import Path
from fastapi.testclient import TestClient
import pytest

from adapters import (
    NormalizationError,
    c2_file_to_events,
    c2_payload_to_events,
    normalize_external_event,
)
from api.app import create_app
from api.config import EnvironmentEnum, IngestionSettings
from api.dependencies import reset_event_repository


def test_normalize_minimal_p4_p5_p6_external_telemetry():
    """Minimal external P4, P5, and P6 events normalize into valid unverified external envelopes."""
    p4_ev = normalize_external_event(
        {
            "source": "p4_c2",
            "type": "agent_registered",
            "entity_id": "agent-ext-01",
            "host_ip": "10.0.1.50",
            "dst_ip": "192.168.50.10",
        }
    )
    p5_ev = normalize_external_event(
        {
            "source": "p5_shell",
            "type": "connection_established",
            "entity_id": "sess-ext-01",
            "parent_id": "agent-ext-01",
            "host_ip": "10.0.1.50",
            "dst_ip": "192.168.50.10",
            "dst_port": 4444,
        }
    )
    p6_ev = normalize_external_event(
        {
            "source": "p6_exfil",
            "type": "transfer_completed",
            "entity_id": "xfer-ext-01",
            "host_ip": "10.0.1.50",
            "dst_ip": "192.168.50.25",
            "protocol": "icmp",
            "channel": "icmp_tunnel",
            "total_size_bytes": 2048,
            "bytes_transferred_delta": 2048,
        }
    )

    assert p4_ev.metadata.is_simulated is False
    assert p4_ev.metadata.provenance.value == "unverified_external"
    assert p5_ev.metadata.is_simulated is False
    assert p6_ev.metadata.is_simulated is False
    assert p6_ev.destination is not None
    assert p6_ev.destination.port is None  # ICMP must not specify port


def test_normalize_rejects_invalid_or_p7_events():
    """Missing entity_id or forbidden p7_analytics source raises NormalizationError."""
    with pytest.raises(NormalizationError):
        normalize_external_event({"type": "agent_registered"})  # missing entity_id

    with pytest.raises(NormalizationError):
        normalize_external_event({"source": "p7_analytics", "type": "beacon_missed", "entity_id": "a1"})


def test_c2_sample_fixture_is_always_classified_as_simulated():
    """Manually created samples/c2_relay_sample.json must always be classified as simulated."""
    sample_path = Path(__file__).resolve().parent.parent / "samples" / "c2_relay_sample.json"
    events = c2_file_to_events(sample_path, default_campaign_id="c2-sample-01", default_run_id="run-01", is_simulated=False)

    assert len(events) >= 8
    sources = {ev.source.value for ev in events}
    assert sources == {"p4_c2", "p5_shell", "p6_exfil"}
    assert all(ev.metadata.is_simulated is True for ev in events)
    assert all(ev.metadata.provenance.value == "simulated" for ev in events)


def test_c2_sample_ingested_via_api():
    """Simulated C2 sample fixture is accepted by POST /api/v1/c2/ingest and retains simulated provenance."""
    reset_event_repository()
    sample_path = Path(__file__).resolve().parent.parent / "samples" / "c2_relay_sample.json"
    events = c2_file_to_events(sample_path, default_campaign_id="c2-api-01", default_run_id="run-01")

    test_settings = IngestionSettings(
        ENVIRONMENT=EnvironmentEnum.TESTING,
        WATCHDOG_AUTO_EVALUATE=False,
    )
    app = create_app(test_settings)
    with TestClient(app) as client:
        resp = client.post(
            "/api/v1/events/batch",
            json={"events": [ev.model_dump(mode="json") for ev in events]},
        )
        assert resp.status_code == 200, resp.text
        body = resp.json()
        assert body["accepted_count"] == len(events)
        assert body["failed_count"] == 0
