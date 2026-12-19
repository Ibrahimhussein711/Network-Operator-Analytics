"""
C2-First Defensive Telemetry Simulation Scenarios for Project 07.

All scenarios emit raw P4 C2-format payloads that MUST pass through
adapters/c2_adapter.py -> adapters/normalizer.py -> CommonEventEnvelope
and the standard ingestion/tracking/watchdog/storage pipeline.

Every generated event is explicitly marked `is_simulated=True` and
`provenance="simulated"`.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import random
from typing import Any, Callable, Dict, List, Optional
from uuid import uuid4

from adapters.c2_adapter import c2_payload_to_events
from models.envelope import CommonEventEnvelope


@dataclass(frozen=True)
class C2ScenarioDefinition:
    """Metadata and builder reference for a C2 synthetic scenario."""

    scenario_id: str
    name: str
    description: str
    expected_outcome: str
    builder: Callable[[str, str, Optional[int]], List[Dict[str, Any]]]
    triggers_watchdog: bool = False


def _short_id(rng: Optional[random.Random], length: int = 6) -> str:
    if rng is None:
        return uuid4().hex[:length]
    return "".join(rng.choices("0123456789abcdef", k=length))


def _seeded_rng(seed: Optional[int], scope: str) -> Optional[random.Random]:
    if seed is None:
        return None
    return random.Random(f"{seed}:{scope}")


def _det_uuid(rng: Optional[random.Random]) -> str:
    if rng is None:
        return str(uuid4())
    return str(
        uuid4().__class__(
            int=rng.getrandbits(128),
            version=4,
        )
    )


def _iso_offset(base: datetime, seconds: int) -> str:
    return (base + timedelta(seconds=seconds)).isoformat().replace("+00:00", "Z")


def build_normal_c2_lifecycle(
    campaign_id: str = "c2-sim-normal",
    run_id: str = "run-01",
    seed: Optional[int] = None,
) -> List[Dict[str, Any]]:
    """
    Scenario 1: Normal C2 Lifecycle
    Simulates: REGISTERED -> ACTIVE -> TASK_STARTED -> TASK_PROGRESS -> TASK_COMPLETED -> AGENT_STOPPED.
    Note: `agent_stopped` is a synthetic/optional C2 lifecycle event and does not claim verified P4 compatibility.
    """
    rng = _seeded_rng(seed, f"normal:{campaign_id}:{run_id}")
    base_ts = datetime(2026, 1, 15, 10, 0, 0, tzinfo=timezone.utc) if seed is not None else datetime.now(timezone.utc)
    suffix = _short_id(rng)
    agent_id = f"c2-agent-{suffix}"
    task_id = f"c2-task-{suffix}"
    c2_server_id = "p4-c2-sim-core"

    return [
        {
            "event_id": _det_uuid(rng),
            "kind": "agent_registered",
            "campaign_id": campaign_id,
            "run_id": run_id,
            "ts": _iso_offset(base_ts, 0),
            "c2_server_id": c2_server_id,
            "agent_id": agent_id,
            "host_id": f"sim-wkstn-{suffix}",
            "host_ip": "10.30.10.15",
            "host_role": "target",
            "c2_ip": "198.51.100.10",
            "c2_port": 443,
            "channel": "https",
            "beacon_interval_sec": 30,
            "timeout_sec": 120,
            "is_simulated": True,
        },
        {
            "event_id": _det_uuid(rng),
            "kind": "beacon_checkin",
            "campaign_id": campaign_id,
            "run_id": run_id,
            "ts": _iso_offset(base_ts, 5),
            "c2_server_id": c2_server_id,
            "agent_id": agent_id,
            "host_id": f"sim-wkstn-{suffix}",
            "host_ip": "10.30.10.15",
            "host_role": "target",
            "c2_ip": "198.51.100.10",
            "c2_port": 443,
            "channel": "https",
            "beacon_counter": 1,
            "latency_ms": 22,
            "is_simulated": True,
        },
        {
            "event_id": _det_uuid(rng),
            "kind": "task_started",
            "campaign_id": campaign_id,
            "run_id": run_id,
            "ts": _iso_offset(base_ts, 10),
            "c2_server_id": c2_server_id,
            "agent_id": agent_id,
            "task_id": task_id,
            "host_id": f"sim-wkstn-{suffix}",
            "host_ip": "10.30.10.15",
            "host_role": "target",
            "c2_ip": "198.51.100.10",
            "c2_port": 443,
            "channel": "https",
            "timeout_sec": 120,
            "is_simulated": True,
        },
        {
            "event_id": _det_uuid(rng),
            "kind": "task_progress",
            "campaign_id": campaign_id,
            "run_id": run_id,
            "ts": _iso_offset(base_ts, 14),
            "c2_server_id": c2_server_id,
            "agent_id": agent_id,
            "task_id": task_id,
            "host_id": f"sim-wkstn-{suffix}",
            "host_ip": "10.30.10.15",
            "host_role": "target",
            "c2_ip": "198.51.100.10",
            "c2_port": 443,
            "progress_percent": 50,
            "output_chunk_index": 0,
            "partial_output_len": 512,
            "is_simulated": True,
        },
        {
            "event_id": _det_uuid(rng),
            "kind": "task_completed",
            "campaign_id": campaign_id,
            "run_id": run_id,
            "ts": _iso_offset(base_ts, 18),
            "c2_server_id": c2_server_id,
            "agent_id": agent_id,
            "task_id": task_id,
            "host_id": f"sim-wkstn-{suffix}",
            "host_ip": "10.30.10.15",
            "host_role": "target",
            "c2_ip": "198.51.100.10",
            "c2_port": 443,
            "duration_ms": 1450,
            "output_summary": "Host inventory completed cleanly",
            "output_bytes": 1024,
            "is_simulated": True,
        },
        {
            "event_id": _det_uuid(rng),
            "kind": "agent_stopped",
            "campaign_id": campaign_id,
            "run_id": run_id,
            "ts": _iso_offset(base_ts, 25),
            "c2_server_id": c2_server_id,
            "agent_id": agent_id,
            "host_id": f"sim-wkstn-{suffix}",
            "host_ip": "10.30.10.15",
            "host_role": "target",
            "c2_ip": "198.51.100.10",
            "c2_port": 443,
            "exit_reason": "normal_shutdown",
            "total_uptime_sec": 25,
            "tasks_completed_count": 1,
            "is_simulated": True,
        },
    ]


def build_multi_agent_host_correlation(
    campaign_id: str = "c2-sim-multi-host",
    run_id: str = "run-01",
    seed: Optional[int] = None,
) -> List[Dict[str, Any]]:
    """
    Scenario 2: Multi-Agent Host Correlation
    Simulates multiple C2 agents across target and lateral pivot hosts,
    parent-child task/exfil correlation, and pivot host identification.
    """
    rng = _seeded_rng(seed, f"multi:{campaign_id}:{run_id}")
    base_ts = datetime(2026, 1, 15, 11, 0, 0, tzinfo=timezone.utc) if seed is not None else datetime.now(timezone.utc)
    suffix = _short_id(rng)
    agent_primary = f"c2-agent-entry-{suffix}"
    agent_pivot = f"c2-agent-pivot-{suffix}"
    task_recon = f"c2-task-recon-{suffix}"
    task_pivot = f"c2-task-pivot-{suffix}"
    xfer_pivot = f"c2-exfil-pivot-{suffix}"
    c2_server_id = "p4-c2-sim-core"

    return [
        {
            "event_id": _det_uuid(rng),
            "kind": "agent_registered",
            "campaign_id": campaign_id,
            "run_id": run_id,
            "ts": _iso_offset(base_ts, 0),
            "c2_server_id": c2_server_id,
            "agent_id": agent_primary,
            "host_id": f"sim-entry-{suffix}",
            "host_ip": "10.30.20.10",
            "host_role": "target",
            "c2_ip": "198.51.100.10",
            "c2_port": 443,
            "channel": "https",
            "timeout_sec": 120,
            "is_simulated": True,
        },
        {
            "event_id": _det_uuid(rng),
            "kind": "task_started",
            "campaign_id": campaign_id,
            "run_id": run_id,
            "ts": _iso_offset(base_ts, 4),
            "c2_server_id": c2_server_id,
            "agent_id": agent_primary,
            "task_id": task_recon,
            "host_id": f"sim-entry-{suffix}",
            "host_ip": "10.30.20.10",
            "host_role": "target",
            "c2_ip": "198.51.100.10",
            "c2_port": 443,
            "timeout_sec": 120,
            "is_simulated": True,
        },
        {
            "event_id": _det_uuid(rng),
            "kind": "task_completed",
            "campaign_id": campaign_id,
            "run_id": run_id,
            "ts": _iso_offset(base_ts, 10),
            "c2_server_id": c2_server_id,
            "agent_id": agent_primary,
            "task_id": task_recon,
            "host_id": f"sim-entry-{suffix}",
            "host_ip": "10.30.20.10",
            "host_role": "target",
            "c2_ip": "198.51.100.10",
            "c2_port": 443,
            "output_summary": "Identified internal pivot host 10.30.30.55",
            "output_bytes": 2048,
            "is_simulated": True,
        },
        {
            "event_id": _det_uuid(rng),
            "kind": "agent_registered",
            "campaign_id": campaign_id,
            "run_id": run_id,
            "ts": _iso_offset(base_ts, 15),
            "c2_server_id": c2_server_id,
            "agent_id": agent_pivot,
            "host_id": f"sim-pivot-{suffix}",
            "host_ip": "10.30.30.55",
            "host_role": "pivot",
            "c2_ip": "198.51.100.10",
            "c2_port": 53,
            "protocol": "dns",
            "channel": "dns",
            "timeout_sec": 120,
            "is_simulated": True,
        },
        {
            "event_id": _det_uuid(rng),
            "kind": "task_started",
            "campaign_id": campaign_id,
            "run_id": run_id,
            "ts": _iso_offset(base_ts, 20),
            "c2_server_id": c2_server_id,
            "agent_id": agent_pivot,
            "task_id": task_pivot,
            "host_id": f"sim-pivot-{suffix}",
            "host_ip": "10.30.30.55",
            "host_role": "pivot",
            "c2_ip": "198.51.100.10",
            "c2_port": 53,
            "protocol": "dns",
            "channel": "dns",
            "timeout_sec": 120,
            "is_simulated": True,
        },
        {
            "event_id": _det_uuid(rng),
            "kind": "task_completed",
            "campaign_id": campaign_id,
            "run_id": run_id,
            "ts": _iso_offset(base_ts, 26),
            "c2_server_id": c2_server_id,
            "agent_id": agent_pivot,
            "task_id": task_pivot,
            "host_id": f"sim-pivot-{suffix}",
            "host_ip": "10.30.30.55",
            "host_role": "pivot",
            "c2_ip": "198.51.100.10",
            "c2_port": 53,
            "protocol": "dns",
            "output_summary": "Pivot host correlation verified",
            "output_bytes": 1280,
            "is_simulated": True,
        },
        {
            "event_id": _det_uuid(rng),
            "kind": "exfil_started",
            "campaign_id": campaign_id,
            "run_id": run_id,
            "ts": _iso_offset(base_ts, 30),
            "c2_server_id": c2_server_id,
            "agent_id": agent_pivot,
            "transfer_id": xfer_pivot,
            "host_id": f"sim-pivot-{suffix}",
            "host_ip": "10.30.30.55",
            "host_role": "pivot",
            "c2_ip": "198.51.100.30",
            "c2_port": 53,
            "protocol": "dns",
            "channel": "dns_tunnel",
            "total_size_bytes": 2048,
            "chunk_size_bytes": 1024,
            "timeout_sec": 120,
            "is_simulated": True,
        },
        {
            "event_id": _det_uuid(rng),
            "kind": "exfil_completed",
            "campaign_id": campaign_id,
            "run_id": run_id,
            "ts": _iso_offset(base_ts, 36),
            "c2_server_id": c2_server_id,
            "agent_id": agent_pivot,
            "transfer_id": xfer_pivot,
            "host_id": f"sim-pivot-{suffix}",
            "host_ip": "10.30.30.55",
            "host_role": "pivot",
            "c2_ip": "198.51.100.30",
            "c2_port": 53,
            "protocol": "dns",
            "channel": "dns_tunnel",
            "total_size_bytes": 2048,
            "chunks_total": 2,
            "bytes_transferred_delta": 2048,
            "is_simulated": True,
        },
        {
            "event_id": _det_uuid(rng),
            "kind": "agent_stopped",
            "campaign_id": campaign_id,
            "run_id": run_id,
            "ts": _iso_offset(base_ts, 40),
            "c2_server_id": c2_server_id,
            "agent_id": agent_primary,
            "host_id": f"sim-entry-{suffix}",
            "host_ip": "10.30.20.10",
            "host_role": "target",
            "c2_ip": "198.51.100.10",
            "c2_port": 443,
            "exit_reason": "normal_shutdown",
            "total_uptime_sec": 40,
            "tasks_completed_count": 1,
            "is_simulated": True,
        },
        {
            "event_id": _det_uuid(rng),
            "kind": "agent_stopped",
            "campaign_id": campaign_id,
            "run_id": run_id,
            "ts": _iso_offset(base_ts, 42),
            "c2_server_id": c2_server_id,
            "agent_id": agent_pivot,
            "host_id": f"sim-pivot-{suffix}",
            "host_ip": "10.30.30.55",
            "host_role": "pivot",
            "c2_ip": "198.51.100.10",
            "c2_port": 53,
            "protocol": "dns",
            "exit_reason": "normal_shutdown",
            "total_uptime_sec": 27,
            "tasks_completed_count": 1,
            "is_simulated": True,
        },
    ]


def build_shell_lifecycle(
    campaign_id: str = "c2-sim-shell",
    run_id: str = "run-01",
    seed: Optional[int] = None,
) -> List[Dict[str, Any]]:
    """
    Scenario 3: Shell Lifecycle
    Simulates a C2-relayed interactive shell lifecycle:
    requested -> established -> activity -> closed, correlated to the parent C2 agent.
    """
    rng = _seeded_rng(seed, f"shell:{campaign_id}:{run_id}")
    base_ts = datetime(2026, 1, 15, 12, 0, 0, tzinfo=timezone.utc) if seed is not None else datetime.now(timezone.utc)
    suffix = _short_id(rng)
    agent_id = f"c2-agent-sh-{suffix}"
    session_id = f"c2-shell-{suffix}"
    c2_server_id = "p4-c2-sim-core"

    return [
        {
            "event_id": _det_uuid(rng),
            "kind": "agent_registered",
            "campaign_id": campaign_id,
            "run_id": run_id,
            "ts": _iso_offset(base_ts, 0),
            "c2_server_id": c2_server_id,
            "agent_id": agent_id,
            "host_id": f"sim-srv-{suffix}",
            "host_ip": "10.30.40.22",
            "host_role": "target",
            "c2_ip": "198.51.100.10",
            "c2_port": 443,
            "channel": "https",
            "timeout_sec": 120,
            "is_simulated": True,
        },
        {
            "event_id": _det_uuid(rng),
            "kind": "shell_requested",
            "campaign_id": campaign_id,
            "run_id": run_id,
            "ts": _iso_offset(base_ts, 4),
            "c2_server_id": c2_server_id,
            "agent_id": agent_id,
            "session_id": session_id,
            "host_id": f"sim-srv-{suffix}",
            "host_ip": "10.30.40.22",
            "host_role": "target",
            "c2_ip": "198.51.100.20",
            "c2_port": 4444,
            "protocol": "tcp",
            "shell_technique": "tcp_reverse",
            "timeout_sec": 60,
            "is_simulated": True,
        },
        {
            "event_id": _det_uuid(rng),
            "kind": "shell_established",
            "campaign_id": campaign_id,
            "run_id": run_id,
            "ts": _iso_offset(base_ts, 7),
            "c2_server_id": c2_server_id,
            "agent_id": agent_id,
            "session_id": session_id,
            "host_id": f"sim-srv-{suffix}",
            "host_ip": "10.30.40.22",
            "host_role": "target",
            "c2_ip": "198.51.100.20",
            "c2_port": 4444,
            "protocol": "tcp",
            "shell_technique": "tcp_reverse",
            "handshake_duration_ms": 95,
            "timeout_sec": 120,
            "is_simulated": True,
        },
        {
            "event_id": _det_uuid(rng),
            "kind": "shell_activity",
            "campaign_id": campaign_id,
            "run_id": run_id,
            "ts": _iso_offset(base_ts, 14),
            "c2_server_id": c2_server_id,
            "agent_id": agent_id,
            "session_id": session_id,
            "host_id": f"sim-srv-{suffix}",
            "host_ip": "10.30.40.22",
            "host_role": "target",
            "c2_ip": "198.51.100.20",
            "c2_port": 4444,
            "protocol": "tcp",
            "shell_technique": "tcp_reverse",
            "command_count": 3,
            "uptime_sec": 7,
            "is_simulated": True,
        },
        {
            "event_id": _det_uuid(rng),
            "kind": "shell_closed",
            "campaign_id": campaign_id,
            "run_id": run_id,
            "ts": _iso_offset(base_ts, 22),
            "c2_server_id": c2_server_id,
            "agent_id": agent_id,
            "session_id": session_id,
            "host_id": f"sim-srv-{suffix}",
            "host_ip": "10.30.40.22",
            "host_role": "target",
            "c2_ip": "198.51.100.20",
            "c2_port": 4444,
            "protocol": "tcp",
            "shell_technique": "tcp_reverse",
            "exit_reason": "operator_closed",
            "total_duration_sec": 15,
            "total_commands": 3,
            "is_simulated": True,
        },
        {
            "event_id": _det_uuid(rng),
            "kind": "agent_stopped",
            "campaign_id": campaign_id,
            "run_id": run_id,
            "ts": _iso_offset(base_ts, 26),
            "c2_server_id": c2_server_id,
            "agent_id": agent_id,
            "host_id": f"sim-srv-{suffix}",
            "host_ip": "10.30.40.22",
            "host_role": "target",
            "c2_ip": "198.51.100.10",
            "c2_port": 443,
            "exit_reason": "normal_shutdown",
            "total_uptime_sec": 26,
            "tasks_completed_count": 0,
            "is_simulated": True,
        },
    ]


def build_exfiltration_lifecycle(
    campaign_id: str = "c2-sim-exfil",
    run_id: str = "run-01",
    seed: Optional[int] = None,
) -> List[Dict[str, Any]]:
    """
    Scenario 4: Exfiltration Lifecycle
    Simulates C2-relayed exfiltration transfer: started -> progress -> completed.
    """
    rng = _seeded_rng(seed, f"exfil:{campaign_id}:{run_id}")
    base_ts = datetime(2026, 1, 15, 13, 0, 0, tzinfo=timezone.utc) if seed is not None else datetime.now(timezone.utc)
    suffix = _short_id(rng)
    agent_id = f"c2-agent-ex-{suffix}"
    transfer_id = f"c2-exfil-{suffix}"
    c2_server_id = "p4-c2-sim-core"

    return [
        {
            "event_id": _det_uuid(rng),
            "kind": "agent_registered",
            "campaign_id": campaign_id,
            "run_id": run_id,
            "ts": _iso_offset(base_ts, 0),
            "c2_server_id": c2_server_id,
            "agent_id": agent_id,
            "host_id": f"sim-db-{suffix}",
            "host_ip": "10.30.50.30",
            "host_role": "target",
            "c2_ip": "198.51.100.10",
            "c2_port": 443,
            "channel": "https",
            "timeout_sec": 120,
            "is_simulated": True,
        },
        {
            "event_id": _det_uuid(rng),
            "kind": "exfil_started",
            "campaign_id": campaign_id,
            "run_id": run_id,
            "ts": _iso_offset(base_ts, 4),
            "c2_server_id": c2_server_id,
            "agent_id": agent_id,
            "transfer_id": transfer_id,
            "host_id": f"sim-db-{suffix}",
            "host_ip": "10.30.50.30",
            "host_role": "target",
            "c2_ip": "198.51.100.30",
            "c2_port": 443,
            "protocol": "https",
            "channel": "https_beacon",
            "total_size_bytes": 4096,
            "chunk_size_bytes": 2048,
            "timeout_sec": 90,
            "is_simulated": True,
        },
        {
            "event_id": _det_uuid(rng),
            "kind": "exfil_progress",
            "campaign_id": campaign_id,
            "run_id": run_id,
            "ts": _iso_offset(base_ts, 8),
            "c2_server_id": c2_server_id,
            "agent_id": agent_id,
            "transfer_id": transfer_id,
            "host_id": f"sim-db-{suffix}",
            "host_ip": "10.30.50.30",
            "host_role": "target",
            "c2_ip": "198.51.100.30",
            "c2_port": 443,
            "protocol": "https",
            "channel": "https_beacon",
            "chunk_index": 0,
            "chunks_total": 2,
            "bytes_transferred_total": 2048,
            "total_size_bytes": 4096,
            "bytes_transferred_delta": 2048,
            "is_simulated": True,
        },
        {
            "event_id": _det_uuid(rng),
            "kind": "exfil_completed",
            "campaign_id": campaign_id,
            "run_id": run_id,
            "ts": _iso_offset(base_ts, 12),
            "c2_server_id": c2_server_id,
            "agent_id": agent_id,
            "transfer_id": transfer_id,
            "host_id": f"sim-db-{suffix}",
            "host_ip": "10.30.50.30",
            "host_role": "target",
            "c2_ip": "198.51.100.30",
            "c2_port": 443,
            "protocol": "https",
            "channel": "https_beacon",
            "total_size_bytes": 4096,
            "chunks_total": 2,
            "total_duration_sec": 8.0,
            "bytes_transferred_delta": 2048,
            "is_simulated": True,
        },
        {
            "event_id": _det_uuid(rng),
            "kind": "agent_stopped",
            "campaign_id": campaign_id,
            "run_id": run_id,
            "ts": _iso_offset(base_ts, 16),
            "c2_server_id": c2_server_id,
            "agent_id": agent_id,
            "host_id": f"sim-db-{suffix}",
            "host_ip": "10.30.50.30",
            "host_role": "target",
            "c2_ip": "198.51.100.10",
            "c2_port": 443,
            "exit_reason": "normal_shutdown",
            "total_uptime_sec": 16,
            "tasks_completed_count": 0,
            "is_simulated": True,
        },
    ]


def build_beacon_lost_agent_stall(
    campaign_id: str = "c2-sim-stall",
    run_id: str = "run-01",
    seed: Optional[int] = None,
) -> List[Dict[str, Any]]:
    """
    Scenario 5: Beacon Lost / Agent Stall
    Simulates agent registration and normal beacon activity with a short timeout_sec,
    followed by beacon interruption so WatchdogEngine emits a genuine beacon_missed alert.
    """
    rng = _seeded_rng(seed, f"stall:{campaign_id}:{run_id}")
    base_ts = datetime(2026, 1, 15, 14, 0, 0, tzinfo=timezone.utc) if seed is not None else datetime.now(timezone.utc)
    suffix = _short_id(rng)
    agent_id = f"c2-agent-stall-{suffix}"
    c2_server_id = "p4-c2-sim-core"

    return [
        {
            "event_id": _det_uuid(rng),
            "kind": "agent_registered",
            "campaign_id": campaign_id,
            "run_id": run_id,
            "ts": _iso_offset(base_ts, 0),
            "c2_server_id": c2_server_id,
            "agent_id": agent_id,
            "host_id": f"sim-edge-{suffix}",
            "host_ip": "10.30.60.77",
            "host_role": "target",
            "c2_ip": "198.51.100.10",
            "c2_port": 443,
            "channel": "https",
            "beacon_interval_sec": 1,
            "timeout_sec": 1,
            "is_simulated": True,
        },
        {
            "event_id": _det_uuid(rng),
            "kind": "beacon_checkin",
            "campaign_id": campaign_id,
            "run_id": run_id,
            "ts": _iso_offset(base_ts, 1),
            "c2_server_id": c2_server_id,
            "agent_id": agent_id,
            "host_id": f"sim-edge-{suffix}",
            "host_ip": "10.30.60.77",
            "host_role": "target",
            "c2_ip": "198.51.100.10",
            "c2_port": 443,
            "channel": "https",
            "beacon_counter": 1,
            "latency_ms": 34,
            "timeout_sec": 1,
            "is_simulated": True,
        },
    ]


def build_beacon_recovery_event(
    campaign_id: str,
    run_id: str,
    agent_id: str,
    ts: Optional[datetime] = None,
    seed: Optional[int] = None,
    beacon_counter: int = 2,
    host_id: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Generates a valid fresh `beacon_checkin` payload for Path A (Temporary Disconnection)
    of Scenario 5 (`beacon_lost_agent_stall`) to recover a STALLED agent back to ACTIVE.
    """
    rng = _seeded_rng(seed, f"recovery:{campaign_id}:{run_id}:{agent_id}:{beacon_counter}")
    eff_ts = ts or datetime.now(timezone.utc)
    return {
        "event_id": _det_uuid(rng),
        "kind": "beacon_checkin",
        "campaign_id": campaign_id,
        "run_id": run_id,
        "ts": eff_ts.isoformat().replace("+00:00", "Z"),
        "c2_server_id": "p4-c2-sim-core",
        "agent_id": agent_id,
        "host_id": host_id or "sim-edge-01",
        "host_ip": "10.30.60.77",
        "host_role": "target",
        "c2_ip": "198.51.100.10",
        "c2_port": 443,
        "channel": "https",
        "beacon_counter": beacon_counter,
        "latency_ms": 28,
        "timeout_sec": 30,
        "is_simulated": True,
    }


def build_beacon_followup_and_stop_events(
    campaign_id: str,
    run_id: str,
    agent_id: str,
    host_id: str,
    base_ts: datetime,
    seed: Optional[int] = None,
) -> List[Dict[str, Any]]:
    """
    Generates resumed periodic heartbeat + explicit `agent_stopped` after recovery
    so Path A finishes cleanly without leaving a simulated agent ACTIVE indefinitely.
    """
    rng = _seeded_rng(seed, f"followup:{campaign_id}:{run_id}:{agent_id}")
    return [
        {
            "event_id": _det_uuid(rng),
            "kind": "beacon_checkin",
            "campaign_id": campaign_id,
            "run_id": run_id,
            "ts": _iso_offset(base_ts, 1),
            "c2_server_id": "p4-c2-sim-core",
            "agent_id": agent_id,
            "host_id": host_id,
            "host_ip": "10.30.60.77",
            "host_role": "target",
            "c2_ip": "198.51.100.10",
            "c2_port": 443,
            "channel": "https",
            "beacon_counter": 3,
            "latency_ms": 24,
            "timeout_sec": 30,
            "is_simulated": True,
        },
        {
            "event_id": _det_uuid(rng),
            "kind": "agent_stopped",
            "campaign_id": campaign_id,
            "run_id": run_id,
            "ts": _iso_offset(base_ts, 2),
            "c2_server_id": "p4-c2-sim-core",
            "agent_id": agent_id,
            "host_id": host_id,
            "host_ip": "10.30.60.77",
            "host_role": "target",
            "c2_ip": "198.51.100.10",
            "c2_port": 443,
            "exit_reason": "normal_shutdown_after_recovery",
            "total_uptime_sec": 4,
            "tasks_completed_count": 0,
            "is_simulated": True,
        },
    ]


C2_SCENARIOS: Dict[str, C2ScenarioDefinition] = {
    "normal_c2_lifecycle": C2ScenarioDefinition(
        scenario_id="normal_c2_lifecycle",
        name="1. Normal C2 Lifecycle",
        description="Agent registration, beacon check-in, task started/progress/completed, and explicit agent_stopped.",
        expected_outcome="Task and Agent both reach COMPLETED/STOPPED cleanly with zero stall alerts.",
        builder=build_normal_c2_lifecycle,
    ),
    "multi_agent_host_correlation": C2ScenarioDefinition(
        scenario_id="multi_agent_host_correlation",
        name="2. Multi-Agent Host Correlation",
        description="Two independent agents across target and pivot hosts, recon/pivot tasks, DNS exfil, and explicit agent_stopped for each.",
        expected_outcome="Tasks & exfil COMPLETED; both agents STOPPED / SUCCESS with zero stall alerts.",
        builder=build_multi_agent_host_correlation,
    ),
    "shell_lifecycle": C2ScenarioDefinition(
        scenario_id="shell_lifecycle",
        name="3. Shell Lifecycle",
        description="Agent registration, C2-relayed shell requested/established/activity/closed, and explicit agent_stopped.",
        expected_outcome="Shell CLOSED, Agent STOPPED / SUCCESS, Watchdog stopped with zero timeouts.",
        builder=build_shell_lifecycle,
    ),
    "exfiltration_lifecycle": C2ScenarioDefinition(
        scenario_id="exfiltration_lifecycle",
        name="4. Exfiltration Lifecycle",
        description="Agent registration, C2-relayed transfer started/progress/completed, and explicit agent_stopped.",
        expected_outcome="Transfer COMPLETED, Agent STOPPED / SUCCESS, Watchdog stopped with zero timeouts.",
        builder=build_exfiltration_lifecycle,
    ),
    "beacon_lost_agent_stall": C2ScenarioDefinition(
        scenario_id="beacon_lost_agent_stall",
        name="5. Beacon Lost / Agent Stall",
        description="Supports Path A (STALLED -> fresh beacon -> ACTIVE/RECOVERED) and Path B (STALLED -> grace expiry -> TIMED_OUT).",
        expected_outcome="Path A: Agent ACTIVE & alert RESOLVED. Path B: Agent TIMED_OUT & alert TIMED_OUT.",
        builder=build_beacon_lost_agent_stall,
        triggers_watchdog=True,
    ),
}


def list_c2_scenarios() -> List[Dict[str, Any]]:
    """Returns metadata for all 5 C2 synthetic scenarios."""
    return [
        {
            "scenario_id": s.scenario_id,
            "name": s.name,
            "description": s.description,
            "expected_outcome": s.expected_outcome,
            "triggers_watchdog": s.triggers_watchdog,
        }
        for s in C2_SCENARIOS.values()
    ]


def generate_c2_scenario_payloads(
    scenario_id: str,
    campaign_id: Optional[str] = None,
    run_id: str = "run-01",
    seed: Optional[int] = None,
) -> List[Dict[str, Any]]:
    """Generates raw C2 payload dictionaries for the requested scenario ID."""
    defn = C2_SCENARIOS.get(scenario_id)
    if not defn:
        valid = ", ".join(C2_SCENARIOS.keys())
        raise ValueError(f"Unknown C2 scenario '{scenario_id}'. Valid scenarios: {valid}")
    cid = campaign_id or f"sim-{scenario_id.replace('_', '-')}"
    return defn.builder(cid, run_id, seed)


def generate_c2_scenario_envelopes(
    scenario_id: str,
    campaign_id: Optional[str] = None,
    run_id: str = "run-01",
    seed: Optional[int] = None,
) -> List[CommonEventEnvelope]:
    """
    Generates scenario payloads and routes them through adapters/c2_adapter.py
    and adapters/normalizer.py, returning validated CommonEventEnvelope instances
    marked as simulated.
    """
    raw_items = generate_c2_scenario_payloads(
        scenario_id=scenario_id,
        campaign_id=campaign_id,
        run_id=run_id,
        seed=seed,
    )
    return c2_payload_to_events(
        raw_items,
        default_campaign_id=campaign_id or f"sim-{scenario_id.replace('_', '-')}",
        default_run_id=run_id,
        is_simulated=True,
    )
