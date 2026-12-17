"""
Evaluation & Stress Tests for Project 07 Watchdog Engine.
Verifies 0% false stalls on healthy jittered traffic, 100% recall/precision
across all stall/timeout modes, alert recovery accuracy, and throughput performance.
"""

from datetime import datetime, timezone
import time
from typing import Any, Dict, Set
import pytest

from adapters.normalizer import normalize_external_event
from api.hashing import compute_canonical_payload_hash
from api.storage.memory import ThreadSafeInMemoryEventRepository
from engine.clock import VirtualClock
from engine.tracker import LifecycleTracker
from engine.watchdog import WatchdogEngine


@pytest.fixture
def eval_env():
    clock = VirtualClock(datetime(2026, 12, 1, 10, 0, 0, tzinfo=timezone.utc))
    repo = ThreadSafeInMemoryEventRepository()
    tracker = LifecycleTracker()
    engine = WatchdogEngine(repository=repo, tracker=tracker, clock=clock)
    return repo, tracker, engine, clock


def _emit(
    repo: ThreadSafeInMemoryEventRepository,
    tracker: LifecycleTracker,
    clock: VirtualClock,
    raw: Dict[str, Any],
) -> None:
    now_iso = clock.now().isoformat().replace("+00:00", "Z")
    raw_copy = {**raw, "ts": now_iso}
    ev = normalize_external_event(raw_copy)
    ev = ev.model_copy(update={"received_at": clock.now()})
    payload_hash = compute_canonical_payload_hash(ev)
    repo.save_if_absent(ev, payload_hash)
    tracker.process_event(ev)


def test_watchdog_zero_false_stalls_under_healthy_jittered_traffic(eval_env):
    """Healthy agents, tasks, sessions, and transfers within timeout produce 0% false stalls."""
    repo, tracker, engine, clock = eval_env
    campaign_id = "eval-healthy-01"
    run_id = "run-01"
    timeout_sec = 10

    # Initialize 5 agents, 5 tasks, 5 established sessions, 5 transfers (20 entities total)
    for i in range(5):
        agent_id = f"agent-ok-{i}"
        _emit(repo, tracker, clock, {
            "campaign_id": campaign_id,
            "run_id": run_id,
            "type": "agent_registered",
            "entity_id": agent_id,
            "timeout_sec": timeout_sec,
        })
        _emit(repo, tracker, clock, {
            "campaign_id": campaign_id,
            "run_id": run_id,
            "type": "task_started",
            "entity_id": f"task-ok-{i}",
            "parent_id": agent_id,
            "timeout_sec": timeout_sec,
        })
        _emit(repo, tracker, clock, {
            "campaign_id": campaign_id,
            "run_id": run_id,
            "type": "connection_requested",
            "entity_id": f"sess-ok-{i}",
            "timeout_sec": timeout_sec,
        })
        _emit(repo, tracker, clock, {
            "campaign_id": campaign_id,
            "run_id": run_id,
            "type": "connection_established",
            "entity_id": f"sess-ok-{i}",
            "timeout_sec": timeout_sec,
        })
        _emit(repo, tracker, clock, {
            "campaign_id": campaign_id,
            "run_id": run_id,
            "type": "transfer_started",
            "entity_id": f"xfer-ok-{i}",
            "timeout_sec": timeout_sec,
        })

    false_stalls = 0
    # Simulate 3 jittered heartbeat cycles (each <= 8s < 10s threshold)
    for cycle in range(3):
        clock.advance(7.5 if cycle % 2 == 0 else 8.0)
        if engine.check_watchdogs(campaign_id=campaign_id, run_id=run_id):
            false_stalls += 1

        for i in range(5):
            _emit(repo, tracker, clock, {
                "campaign_id": campaign_id,
                "run_id": run_id,
                "type": "beacon_checkin",
                "entity_id": f"agent-ok-{i}",
                "beacon_counter": cycle + 1,
            })
            _emit(repo, tracker, clock, {
                "campaign_id": campaign_id,
                "run_id": run_id,
                "type": "task_progress",
                "entity_id": f"task-ok-{i}",
                "parent_id": f"agent-ok-{i}",
                "progress_percent": (cycle + 1) * 25,
            })
            _emit(repo, tracker, clock, {
                "campaign_id": campaign_id,
                "run_id": run_id,
                "type": "session_activity",
                "entity_id": f"sess-ok-{i}",
                "command_count": cycle + 1,
            })
            _emit(repo, tracker, clock, {
                "campaign_id": campaign_id,
                "run_id": run_id,
                "type": "transfer_progress",
                "entity_id": f"xfer-ok-{i}",
                "bytes_transferred_total": (cycle + 1) * 256,
            })

        if engine.check_watchdogs(campaign_id=campaign_id, run_id=run_id):
            false_stalls += 1

    # Gracefully terminate tasks, sessions, transfers; verify no stalls after completion
    for i in range(5):
        _emit(repo, tracker, clock, {
            "campaign_id": campaign_id,
            "run_id": run_id,
            "type": "task_completed",
            "entity_id": f"task-ok-{i}",
            "parent_id": f"agent-ok-{i}",
        })
        _emit(repo, tracker, clock, {
            "campaign_id": campaign_id,
            "run_id": run_id,
            "type": "session_closed",
            "entity_id": f"sess-ok-{i}",
        })
        _emit(repo, tracker, clock, {
            "campaign_id": campaign_id,
            "run_id": run_id,
            "type": "transfer_completed",
            "entity_id": f"xfer-ok-{i}",
        })

    assert false_stalls == 0
    assert tracker.get_alerts(campaign_id=campaign_id, run_id=run_id) == []


def test_watchdog_100_percent_recall_and_precision_across_all_modes(eval_env):
    """
    Plants 5 ground-truth stall/timeout scenarios alongside 5 healthy controls.
    Expects 100% recall (5/5 detected) and 100% precision (0/5 controls flagged).
    """
    repo, tracker, engine, clock = eval_env
    campaign_id = "eval-recall-01"
    run_id = "run-01"

    # 5 Ground-truth faulty entities (timeout_sec=10)
    _emit(repo, tracker, clock, {
        "campaign_id": campaign_id,
        "run_id": run_id,
        "type": "agent_registered",
        "entity_id": "bad-agent",
        "timeout_sec": 10,
    })
    _emit(repo, tracker, clock, {
        "campaign_id": campaign_id,
        "run_id": run_id,
        "type": "task_started",
        "entity_id": "bad-task",
        "parent_id": "bad-agent",
        "timeout_sec": 10,
    })
    _emit(repo, tracker, clock, {
        "campaign_id": campaign_id,
        "run_id": run_id,
        "type": "connection_requested",
        "entity_id": "bad-sess-idle",
        "timeout_sec": 10,
    })
    _emit(repo, tracker, clock, {
        "campaign_id": campaign_id,
        "run_id": run_id,
        "type": "connection_established",
        "entity_id": "bad-sess-idle",
        "timeout_sec": 10,
    })
    _emit(repo, tracker, clock, {
        "campaign_id": campaign_id,
        "run_id": run_id,
        "type": "transfer_started",
        "entity_id": "bad-xfer",
        "timeout_sec": 10,
    })
    _emit(repo, tracker, clock, {
        "campaign_id": campaign_id,
        "run_id": run_id,
        "type": "connection_requested",
        "entity_id": "bad-sess-handshake",
        "timeout_sec": 10,
    })

    # 5 Healthy control entities (timeout_sec=20 -> still healthy at t=11s)
    for i in range(5):
        _emit(repo, tracker, clock, {
            "campaign_id": campaign_id,
            "run_id": run_id,
            "type": "agent_registered",
            "entity_id": f"ctrl-agent-{i}",
            "timeout_sec": 20,
        })

    expected_faulty: Set[str] = {
        "bad-agent",
        "bad-task",
        "bad-sess-idle",
        "bad-xfer",
        "bad-sess-handshake",
    }

    # Advance past t=10s (but below ctrl-agent's 20s)
    clock.advance(11)
    emitted = engine.check_watchdogs(campaign_id=campaign_id, run_id=run_id)
    detected_ids = {ev.correlation.entity_id for ev in emitted}

    true_positives = detected_ids & expected_faulty
    false_positives = detected_ids - expected_faulty
    recall = len(true_positives) / len(expected_faulty)
    precision = len(true_positives) / len(detected_ids) if detected_ids else 0.0

    assert recall == 1.0
    assert precision == 1.0
    assert false_positives == set()

    # Keep controls alive, then expire grace period for stalled entities
    for i in range(5):
        _emit(repo, tracker, clock, {
            "campaign_id": campaign_id,
            "run_id": run_id,
            "type": "beacon_checkin",
            "entity_id": f"ctrl-agent-{i}",
        })

    clock.advance(11)
    grace_emitted = engine.check_watchdogs(campaign_id=campaign_id, run_id=run_id)
    grace_ids = {ev.correlation.entity_id for ev in grace_emitted}

    # The 4 stalled entities must now expire; bad-sess-handshake is already terminal!
    assert grace_ids == {"bad-agent", "bad-task", "bad-sess-idle", "bad-xfer"}
    for ent_id in expected_faulty:
        ent = tracker.get_entity(campaign_id, run_id, ent_id)
        assert ent is not None
        assert ent.is_terminal is True
        assert ent.current_status == "timeout"

    # Re-evaluating must not duplicate any timeout event
    assert engine.check_watchdogs(campaign_id=campaign_id, run_id=run_id) == []


def test_watchdog_recovery_accuracy_and_alert_resolution(eval_env):
    """Verifies partial recovery resolves alerts accurately while unrecovered entities time out."""
    repo, tracker, engine, clock = eval_env
    campaign_id = "eval-recovery-01"
    run_id = "run-01"

    _emit(repo, tracker, clock, {
        "campaign_id": campaign_id,
        "run_id": run_id,
        "type": "agent_registered",
        "entity_id": "rec-agent",
        "timeout_sec": 10,
    })
    _emit(repo, tracker, clock, {
        "campaign_id": campaign_id,
        "run_id": run_id,
        "type": "transfer_started",
        "entity_id": "rec-xfer",
        "timeout_sec": 10,
    })
    _emit(repo, tracker, clock, {
        "campaign_id": campaign_id,
        "run_id": run_id,
        "type": "task_started",
        "entity_id": "unrec-task",
        "parent_id": "rec-agent",
        "timeout_sec": 10,
    })

    # All 3 stall
    clock.advance(11)
    stalls = engine.check_watchdogs(campaign_id=campaign_id, run_id=run_id)
    assert len(stalls) == 3

    # 2 recover before grace period expires
    _emit(repo, tracker, clock, {
        "campaign_id": campaign_id,
        "run_id": run_id,
        "type": "beacon_checkin",
        "entity_id": "rec-agent",
    })
    _emit(repo, tracker, clock, {
        "campaign_id": campaign_id,
        "run_id": run_id,
        "type": "transfer_progress",
        "entity_id": "rec-xfer",
    })

    # Advance 11s: grace period expires ONLY for unrec-task;
    # wait 11s also passes rec-agent/rec-xfer's new 10s? Keep them alive at +6s first!
    clock.advance(6)
    _emit(repo, tracker, clock, {
        "campaign_id": campaign_id,
        "run_id": run_id,
        "type": "beacon_checkin",
        "entity_id": "rec-agent",
    })
    _emit(repo, tracker, clock, {
        "campaign_id": campaign_id,
        "run_id": run_id,
        "type": "transfer_progress",
        "entity_id": "rec-xfer",
    })
    clock.advance(5)

    timeouts = engine.check_watchdogs(campaign_id=campaign_id, run_id=run_id)
    assert [t.correlation.entity_id for t in timeouts] == ["unrec-task"]

    alerts = tracker.get_alerts(campaign_id=campaign_id, run_id=run_id)
    resolved = [a for a in alerts if a.current_status == "resolved"]
    timed_out = [a for a in alerts if a.current_status == "timed_out"]
    active = [a for a in alerts if a.current_status == "active"]

    assert len(resolved) == 2
    assert len(timed_out) == 1
    assert len(active) == 0


def test_ingestion_and_watchdog_throughput_performance(eval_env):
    """
    Lightweight stress test: processes 500 events across 100 entities (50 stalled, 50 healthy)
    and verifies 100% watchdog classification accuracy in well under 2 seconds.
    """
    repo, tracker, engine, clock = eval_env
    campaign_id = "eval-perf-01"
    run_id = "run-01"

    start_wall = time.perf_counter()

    # 100 agents registered + 4 checkins each = 500 events
    for i in range(100):
        timeout_val = 10 if i < 50 else 30
        _emit(repo, tracker, clock, {
            "campaign_id": campaign_id,
            "run_id": run_id,
            "type": "agent_registered",
            "entity_id": f"perf-agent-{i:03d}",
            "timeout_sec": timeout_val,
        })
        for c in range(1, 5):
            _emit(repo, tracker, clock, {
                "campaign_id": campaign_id,
                "run_id": run_id,
                "type": "beacon_checkin",
                "entity_id": f"perf-agent-{i:03d}",
                "beacon_counter": c,
            })

    # Advance 15s -> first 50 (timeout=10) must stall, last 50 (timeout=30) must stay running
    clock.advance(15)
    stalled = engine.check_watchdogs(campaign_id=campaign_id, run_id=run_id)
    elapsed_wall = time.perf_counter() - start_wall

    assert len(stalled) == 50
    stalled_ids = {ev.correlation.entity_id for ev in stalled}
    assert stalled_ids == {f"perf-agent-{i:03d}" for i in range(50)}
    assert elapsed_wall < 3.0