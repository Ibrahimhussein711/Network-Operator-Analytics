"""
Pre-packaged operational scenarios for testing and demonstrating Project 07.
Generates correlated event streams modeling real red-team operational campaigns.
"""

import random
from typing import Any, Callable, Dict, List, Optional
from uuid import uuid4

from .p4_generator import P4C2Generator
from .p5_generator import P5ShellGenerator
from .p6_generator import P6ExfilGenerator


def _short_id(rng: Optional[random.Random], length: int = 6) -> str:
    if rng is None:
        return uuid4().hex[:length]
    return "".join(rng.choices("0123456789abcdef", k=length))


def _as_pivot(event: Dict[str, Any]) -> Dict[str, Any]:
    event["host"]["role"] = "pivot"
    return event


def generate_normal_scenario(
    campaign_id: str = "campaign-demo-normal",
    run_id: str = "run-01",
    seed: Optional[int] = None,
) -> List[Dict[str, Any]]:
    """
    1. Normal Run: Complete, healthy red-team campaign run incorporating
    P4 (C2), P5 (Interactive Shell), and P6 (Covert Exfiltration).
    - run-01: Single-host baseline (13 events, 1 target, 3000B DNS exfil).
    - run-02+: Multi-host lateral pivot run (19 events, target + pivot host, 6000B exfil).
    """
    rng = random.Random(seed) if seed is not None else None
    p4 = P4C2Generator(campaign_id=campaign_id, run_id=run_id)
    p5 = P5ShellGenerator(campaign_id=campaign_id, run_id=run_id)
    p6 = P6ExfilGenerator(campaign_id=campaign_id, run_id=run_id)

    agent_id = f"agent-c2-{_short_id(rng)}"
    task_id = f"task-inv-{_short_id(rng)}"
    session_id = f"sess-sh-{_short_id(rng)}"
    transfer_id = f"xfer-dns-{_short_id(rng)}"

    events: List[Dict[str, Any]] = []

    # P4 Agent Registration & Checkin
    events.append(p4.register_agent(agent_id=agent_id, timeout_sec=60))
    events.append(p4.beacon_checkin(agent_id=agent_id, counter=1, latency_ms=28))

    # P5 Interactive Shell requested & established
    events.append(p5.request_connection(session_id=session_id, parent_id=agent_id, timeout_sec=30))
    events.append(p5.establish_connection(session_id=session_id, parent_id=agent_id, timeout_sec=60))
    events.append(p5.record_activity(session_id=session_id, command_count=1, uptime_sec=5, parent_id=agent_id))

    # P4 Task started, progressed, and completed
    events.append(p4.start_task(agent_id=agent_id, task_id=task_id, timeout_sec=60))
    events.append(p4.progress_task(agent_id=agent_id, task_id=task_id, progress_percent=50, bytes_delta=1024))
    events.append(p4.complete_task(agent_id=agent_id, task_id=task_id, duration_ms=1800, output_bytes=2048))

    if run_id == "run-01":
        # P6 Covert DNS Exfiltration (3000B baseline)
        events.append(
            p6.start_transfer(
                transfer_id=transfer_id,
                total_size=3000,
                chunk_size=1000,
                parent_id=agent_id,
                timeout_sec=45,
            )
        )
        events.append(
            p6.progress_transfer(
                transfer_id=transfer_id,
                chunk_index=0,
                chunks_total=3,
                bytes_transferred_total=1000,
                total_size=3000,
                bytes_delta=1000,
                parent_id=agent_id,
            )
        )
        events.append(
            p6.progress_transfer(
                transfer_id=transfer_id,
                chunk_index=1,
                chunks_total=3,
                bytes_transferred_total=2000,
                total_size=3000,
                bytes_delta=1000,
                parent_id=agent_id,
            )
        )
        events.append(
            p6.complete_transfer(
                transfer_id=transfer_id,
                total_size=3000,
                chunks_total=3,
                duration_sec=8.4,
                parent_id=agent_id,
            )
        )
    else:
        # Lateral pivot expansion in run-02+ (distinct host count, pivot node, higher volume)
        p4_pivot = P4C2Generator(
            campaign_id=campaign_id,
            run_id=run_id,
            host_id="pivot-node-02",
            host_ip="10.0.20.42",
        )
        p6_pivot = P6ExfilGenerator(
            campaign_id=campaign_id,
            run_id=run_id,
            host_id="pivot-node-02",
            host_ip="10.0.20.42",
        )
        pivot_agent_id = f"agent-pivot-{_short_id(rng)}"
        pivot_task_id = f"task-pivot-{_short_id(rng)}"

        events.append(_as_pivot(p4_pivot.register_agent(agent_id=pivot_agent_id, timeout_sec=60)))
        events.append(_as_pivot(p4_pivot.beacon_checkin(agent_id=pivot_agent_id, counter=1, latency_ms=42)))
        events.append(_as_pivot(p4_pivot.start_task(agent_id=pivot_agent_id, task_id=pivot_task_id, timeout_sec=60)))
        events.append(
            _as_pivot(
                p4_pivot.complete_task(
                    agent_id=pivot_agent_id,
                    task_id=pivot_task_id,
                    duration_ms=1450,
                    output_bytes=4096,
                )
            )
        )

        # Higher-volume exfiltration from pivot host (6000B across 4 chunks)
        events.append(
            _as_pivot(
                p6_pivot.start_transfer(
                    transfer_id=transfer_id,
                    total_size=6000,
                    chunk_size=1500,
                    parent_id=pivot_agent_id,
                    timeout_sec=45,
                )
            )
        )
        for chunk_idx in range(3):
            events.append(
                _as_pivot(
                    p6_pivot.progress_transfer(
                        transfer_id=transfer_id,
                        chunk_index=chunk_idx,
                        chunks_total=4,
                        bytes_transferred_total=(chunk_idx + 1) * 1500,
                        total_size=6000,
                        bytes_delta=1500,
                        parent_id=pivot_agent_id,
                    )
                )
            )
        events.append(
            _as_pivot(
                p6_pivot.complete_transfer(
                    transfer_id=transfer_id,
                    total_size=6000,
                    chunks_total=4,
                    duration_sec=6.2,
                    parent_id=pivot_agent_id,
                )
            )
        )

    # Close session
    events.append(
        p5.close_session(
            session_id=session_id,
            total_duration_sec=25 if run_id == "run-01" else 40,
            total_commands=1 if run_id == "run-01" else 2,
            parent_id=agent_id,
        )
    )

    return events


def generate_agent_stalled_scenario(
    campaign_id: str = "campaign-demo-agent-stall",
    run_id: str = "run-01",
    seed: Optional[int] = None,
) -> List[Dict[str, Any]]:
    """
    2. Agent Stalled Scenario: Agent registered with a short heartbeat timeout
    and fails to check in, triggering beacon_missed watchdog event.
    """
    rng = random.Random(seed) if seed is not None else None
    p4 = P4C2Generator(campaign_id=campaign_id, run_id=run_id)
    agent_id = f"agent-stall-{_short_id(rng)}"
    return [
        p4.register_agent(agent_id=agent_id, timeout_sec=1),
    ]


def generate_task_stalled_scenario(
    campaign_id: str = "campaign-demo-task-stall",
    run_id: str = "run-01",
    seed: Optional[int] = None,
) -> List[Dict[str, Any]]:
    """
    3. Task Stalled Scenario: Task started under an agent with 1s timeout
    and no progress is emitted, triggering task_stalled.
    """
    rng = random.Random(seed) if seed is not None else None
    p4 = P4C2Generator(campaign_id=campaign_id, run_id=run_id)
    agent_id = f"agent-parent-{_short_id(rng)}"
    task_id = f"task-stall-{_short_id(rng)}"
    return [
        p4.register_agent(agent_id=agent_id, timeout_sec=60),
        p4.start_task(agent_id=agent_id, task_id=task_id, timeout_sec=1),
    ]


def generate_session_handshake_timeout_scenario(
    campaign_id: str = "campaign-demo-handshake-to",
    run_id: str = "run-01",
    seed: Optional[int] = None,
) -> List[Dict[str, Any]]:
    """
    4. Session Handshake Timeout Scenario: Connection requested with 1s timeout
    and never established. Watchdog directly produces timeout_expired (grace=0).
    """
    rng = random.Random(seed) if seed is not None else None
    p5 = P5ShellGenerator(campaign_id=campaign_id, run_id=run_id)
    session_id = f"sess-hs-{_short_id(rng)}"
    return [
        p5.request_connection(session_id=session_id, timeout_sec=1),
    ]


def generate_established_session_stalled_scenario(
    campaign_id: str = "campaign-demo-session-stall",
    run_id: str = "run-01",
    seed: Optional[int] = None,
) -> List[Dict[str, Any]]:
    """
    5. Established Session Stalled Scenario: Shell requested and established with 1s idle timeout.
    No further activity sent, triggering session_stalled.
    """
    rng = random.Random(seed) if seed is not None else None
    p5 = P5ShellGenerator(campaign_id=campaign_id, run_id=run_id)
    session_id = f"sess-est-{_short_id(rng)}"
    return [
        p5.request_connection(session_id=session_id, timeout_sec=30),
        p5.establish_connection(session_id=session_id, timeout_sec=1),
    ]


def generate_transfer_stalled_scenario(
    campaign_id: str = "campaign-demo-xfer-stall",
    run_id: str = "run-01",
    seed: Optional[int] = None,
) -> List[Dict[str, Any]]:
    """
    6. Transfer Stalled Scenario: Chunked transfer started with 1s timeout.
    No subsequent chunks sent, triggering transfer_stalled.
    """
    rng = random.Random(seed) if seed is not None else None
    p6 = P6ExfilGenerator(campaign_id=campaign_id, run_id=run_id)
    transfer_id = f"xfer-stall-{_short_id(rng)}"
    return [
        p6.start_transfer(transfer_id=transfer_id, total_size=5000, chunk_size=1000, timeout_sec=1),
    ]


def generate_mixed_campaign_scenario(
    campaign_id: str = "campaign-demo-mixed",
    run_id: str = "run-01",
    seed: Optional[int] = None,
) -> List[Dict[str, Any]]:
    """
    7. Mixed Campaign: Contains a mix of successful operations and stalled/failing entities
    across multiple sources to demonstrate concurrent operational intelligence.
    """
    events: List[Dict[str, Any]] = []
    # 1. Healthy C2 + Shell (+ Pivot in run-02+)
    events.extend(
        generate_normal_scenario(
            campaign_id=campaign_id,
            run_id=run_id,
            seed=seed,
        )
    )
    # 2. Stalled Agent
    events.extend(
        generate_agent_stalled_scenario(
            campaign_id=campaign_id,
            run_id=run_id,
            seed=(seed + 1) if seed is not None else None,
        )
    )
    # 3. Handshake Timeout Session
    events.extend(
        generate_session_handshake_timeout_scenario(
            campaign_id=campaign_id,
            run_id=run_id,
            seed=(seed + 2) if seed is not None else None,
        )
    )
    # 4. Stalled Transfer
    events.extend(
        generate_transfer_stalled_scenario(
            campaign_id=campaign_id,
            run_id=run_id,
            seed=(seed + 3) if seed is not None else None,
        )
    )
    return events


def generate_stalled_scenario(
    campaign_id: str = "campaign-demo-stall",
    run_id: str = "run-01",
    seed: Optional[int] = None,
) -> List[Dict[str, Any]]:
    """
    Standard stalled scenario: generates 3 entities configured with timeout_sec=1:
    - 1 P4 Agent registered
    - 1 P4 Task started
    - 1 P5 Shell connection requested
    """
    rng = random.Random(seed) if seed is not None else None
    p4 = P4C2Generator(campaign_id=campaign_id, run_id=run_id)
    p5 = P5ShellGenerator(campaign_id=campaign_id, run_id=run_id)
    stalled_agent_id = f"agent-stall-{_short_id(rng)}"
    stalled_task_id = f"task-stall-{_short_id(rng)}"
    unestablished_session_id = f"sess-unest-{_short_id(rng)}"
    return [
        p4.register_agent(agent_id=stalled_agent_id, timeout_sec=1),
        p4.start_task(agent_id=stalled_agent_id, task_id=stalled_task_id, timeout_sec=1),
        p5.request_connection(session_id=unestablished_session_id, timeout_sec=1),
    ]


SCENARIO_BUILDERS: Dict[str, Callable[..., List[Dict[str, Any]]]] = {
    "normal": generate_normal_scenario,
    "agent_stalled": generate_agent_stalled_scenario,
    "task_stalled": generate_task_stalled_scenario,
    "handshake_timeout": generate_session_handshake_timeout_scenario,
    "session_stalled": generate_established_session_stalled_scenario,
    "transfer_stalled": generate_transfer_stalled_scenario,
    "mixed": generate_mixed_campaign_scenario,
    "stalled": generate_stalled_scenario,
}


def generate_scenario(
    scenario_name: str,
    campaign_id: str,
    run_id: str = "run-01",
    seed: Optional[int] = None,
) -> List[Dict[str, Any]]:
    """Generates events for any registered scenario name."""
    builder = SCENARIO_BUILDERS.get(scenario_name)
    if builder is None:
        available = ", ".join(SCENARIO_BUILDERS.keys())
        raise ValueError(f"Unknown scenario '{scenario_name}'. Available: {available}")
    return builder(campaign_id=campaign_id, run_id=run_id, seed=seed)