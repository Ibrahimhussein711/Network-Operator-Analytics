from pathlib import Path
from fastapi.testclient import TestClient
import pytest

from adapters import (
    NormalizationError,
    normalize_external_event,
    parse_zeek_lines,
    zeek_file_to_events,
    zeek_records_to_events,
)
from api.app import create_app
from api.config import EnvironmentEnum, IngestionSettings
from api.dependencies import reset_event_repository


def test_normalize_minimal_p4_p5_p6_real_telemetry():
    """Minimal external P4, P5, and P6 events normalize into valid non-simulated envelopes."""
    p4_ev = normalize_external_event(
        {
            "source": "p4_c2",
            "type": "agent_registered",
            "entity_id": "agent-real-01",
            "host_ip": "10.0.1.50",
            "dst_ip": "192.168.50.10",
        }
    )
    p5_ev = normalize_external_event(
        {
            "source": "p5_shell",
            "type": "connection_established",
            "entity_id": "sess-real-01",
            "parent_id": "agent-real-01",
            "host_ip": "10.0.1.50",
            "dst_ip": "192.168.50.10",
            "dst_port": 4444,
        }
    )
    p6_ev = normalize_external_event(
        {
            "source": "p6_exfil",
            "type": "transfer_completed",
            "entity_id": "xfer-real-01",
            "host_ip": "10.0.1.50",
            "dst_ip": "192.168.50.25",
            "protocol": "icmp",
            "channel": "icmp_tunnel",
            "total_size_bytes": 2048,
            "bytes_transferred_delta": 2048,
        }
    )

    assert p4_ev.metadata.is_simulated is False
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


def test_zeek_sample_file_covers_all_three_sources():
    """Sample Zeek conn.log maps to P4, P5, and P6 events with is_simulated=False."""
    sample_path = Path(__file__).resolve().parent.parent / "samples" / "zeek_conn_sample.log"
    events = zeek_file_to_events(sample_path, campaign_id="zeek-test-01", run_id="run-01")

    assert len(events) >= 7
    sources = {ev.source.value for ev in events}
    assert sources == {"p4_c2", "p5_shell", "p6_exfil"}
    assert all(ev.metadata.is_simulated is False for ev in events)
    assert all(ev.metadata.generator == "zeek-conn-adapter" for ev in events)


def test_zeek_tsv_format_parsing():
    """Standard Zeek TSV #fields format parses cleanly."""
    tsv_lines = [
        "#separator \\x09",
        "#fields\tts\tuid\tid.orig_h\tid.orig_p\tid.resp_h\tid.resp_p\tproto\tservice\tduration\torig_bytes\tresp_bytes\tconn_state",
        "1765785600.0\tCTsv01\t10.0.0.5\t50123\t192.168.1.10\t443\ttcp\tssl\t0.3\t200\t800\tSF",
    ]
    records = parse_zeek_lines(tsv_lines)
    assert len(records) == 1
    events = zeek_records_to_events(records)
    assert len(events) == 1
    assert events[0].source.value == "p4_c2"
    assert events[0].type == "agent_registered"


def test_real_zeek_events_ingested_via_api():
    """Normalized non-simulated Zeek events are accepted by POST /api/v1/events/batch."""
    reset_event_repository()
    sample_path = Path(__file__).resolve().parent.parent / "samples" / "zeek_conn_sample.log"
    events = zeek_file_to_events(sample_path, campaign_id="zeek-api-01", run_id="run-01")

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